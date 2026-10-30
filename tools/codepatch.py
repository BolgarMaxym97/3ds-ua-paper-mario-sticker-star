"""Build code.ips: the game's own RomFS redirection, limited to the files the patch replaces.

    .venv/bin/python tools/codepatch.py      # dist/eur/luma/titles/<TID>/code.ips for the files in ua/

Why: with a luma/titles/<TID>/romfs folder Luma tries the SD card before every RomFS file the
game opens, and on Old 3DS the failed lookups slow every load (in Kirby: Planet Robobot and
A Link Between Worlds the same happened with a single unchanged file in romfs).
src/codepatch/redirect.s goes to the SD card only for paths whose FNV-1a hash is in the table
appended here - exactly the files the patch ships, in luma/titles/<TID>/ua/.

The hook sits where Luma puts its own: past the end of .text, with branches from the first
instruction of fsOpenFileDirectly and fsTryOpenFile (found in this code.bin with Luma's
patterns, see patcher.c findLayeredFsSymbols). Assembling needs clang (Xcode).
"""

from __future__ import annotations

import struct
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from extract import ROOT, TID  # noqa: E402

SOURCE = ROOT / "src/codepatch/redirect.s"
SD_DIR = "ua"  # luma/titles/<TID>/ua - must match sd_path in redirect.s
BASE = 0x100000  # .text load address; code.bin offset = address - BASE

# Function starts in the EUR v0 code.bin, with the instruction each one starts with.
FS_OPEN_FILE_DIRECTLY = (0x017510, 0xE92D5FFF)
FS_TRY_OPEN_FILE = (0x1B57C4, 0xE92D41F0)
FS_MOUNT_ARCHIVE = (0x0333B4, 0xE92D41F0)
FS_REGISTER_ARCHIVE = (0x1B4B40, 0xE92D40F0)


def fnv1a(rel: str) -> int:
    """The hash redirect.s takes of a RomFS path: FNV-1a over its UTF-16 code units."""
    h = 0x811C9DC5
    for unit in struct.unpack(f"<{len(rel)}H", rel.encode("utf-16-le")):
        h = (h ^ unit) * 0x01000193 & 0xFFFFFFFF
    return h


def branch(src: int, dst: int, link: bool = False) -> int:
    return (0xEB000000 if link else 0xEA000000) | ((dst - src) >> 2) - 2 & 0xFFFFFF


def assemble() -> tuple[bytes, dict[str, int]]:
    """The payload bytes and the offsets of its labels."""
    with tempfile.TemporaryDirectory() as tmp:
        obj = Path(tmp) / "redirect.o"
        subprocess.run(["clang", "--target=armv6k-none-eabi", "-c", str(SOURCE), "-o", str(obj)], check=True)
        elf = obj.read_bytes()
    shoff, = struct.unpack_from("<I", elf, 0x20)
    shentsize, shnum, shstrndx = struct.unpack_from("<HHH", elf, 0x2E)
    sections = [struct.unpack_from("<IIIIIIIIII", elf, shoff + i * shentsize) for i in range(shnum)]
    names = sections[shstrndx]

    def name(off: int, table: tuple) -> str:
        start = table[4] + off
        return elf[start:elf.index(b"\0", start)].decode()

    by_name = {name(s[0], names): s for s in sections}
    if ".rel.text" in by_name:
        raise SystemExit("redirect.s needs relocations - keep every reference inside the payload")
    text = by_name[".text"]
    code = elf[text[4]:text[4] + text[5]]
    symtab, strtab = by_name[".symtab"], by_name[".strtab"]
    labels = {}
    for off in range(symtab[4], symtab[4] + symtab[5], 16):
        st_name, value = struct.unpack_from("<II", elf, off)
        label = name(st_name, strtab)
        if label and not label.startswith("$") and label.isidentifier():
            labels[label] = value
    return code, labels


def text_size() -> int:
    exheader = (ROOT / "work" / TID / "exheader.bin").read_bytes()
    return struct.unpack_from("<I", exheader, 0x18)[0]


def build(files: list[str]) -> bytes:
    """The IPS patch that redirects these RomFS paths ("messages/EU_English/global.msbt", ...)."""
    code = (ROOT / "work" / TID / "code.bin").read_bytes()
    for off, first in (FS_OPEN_FILE_DIRECTLY, FS_TRY_OPEN_FILE, FS_MOUNT_ARCHIVE, FS_REGISTER_ARCHIVE):
        if struct.unpack_from("<I", code, off)[0] != first:
            raise SystemExit(f"code.bin at {off:#x} is not the EUR v0 function the hook expects")
    end = text_size()
    payload, at = assemble()
    hashes = sorted({fnv1a(rel) for rel in files})
    if len(hashes) != len(set(files)):
        raise SystemExit("two patch files share a hash - change the hash in codepatch.py and redirect.s")
    if at["hash_count"] != len(payload) - 4:
        raise SystemExit("redirect.s must end with hash_count")
    words = bytearray(payload) + struct.pack(f"<{len(hashes)}I", *hashes)
    struct.pack_into("<I", words, at["hash_count"], len(hashes))
    base = end  # payload offset in code.bin, right after .text
    if base % 4 or base + len(words) > (end + 0xFFF) & ~0xFFF or any(code[base:base + len(words)]):
        raise SystemExit("no free room after .text for the payload")

    def put(label: str, value: int) -> None:
        struct.pack_into("<I", words, at[label], value)

    open_at, try_at = FS_OPEN_FILE_DIRECTLY[0], FS_TRY_OPEN_FILE[0]
    put("open_first", FS_OPEN_FILE_DIRECTLY[1])
    put("open_back", branch(base + at["open_back"], open_at + 4))
    put("try_first", FS_TRY_OPEN_FILE[1])
    put("try_back", branch(base + at["try_back"], try_at + 4))
    put("call_mount", branch(base + at["call_mount"], FS_MOUNT_ARCHIVE[0], link=True))
    put("call_register", branch(base + at["call_register"], FS_REGISTER_ARCHIVE[0], link=True))

    records = [
        (base, bytes(words)),
        (open_at, struct.pack("<I", branch(open_at, base + at["mount"]))),
        (try_at, struct.pack("<I", branch(try_at, base + at["redirect"]))),
    ]
    out = bytearray(b"PATCH")
    for off, data in records:
        out += off.to_bytes(3, "big") + len(data).to_bytes(2, "big") + data
    return bytes(out + b"EOF")


def main() -> None:
    dst = ROOT / "dist/eur/luma/titles" / TID / "code.ips"
    dst.parent.mkdir(parents=True, exist_ok=True)
    files = [p.relative_to(dst.parent / SD_DIR).as_posix() for p in (dst.parent / SD_DIR).rglob("*") if p.is_file()]
    dst.write_bytes(build(files))
    print(f"{dst.relative_to(ROOT)}: {dst.stat().st_size} bytes")


if __name__ == "__main__":
    main()
