"""Round-trip every format the patch rewrites, on the user's own dump.

    .venv/bin/python tools/check_formats.py [--all-blz]

- every MSBT of every language rebuilds to the same bytes;
- both fonts decompress (BLZ) and rebuild (BCFNT) to the same bytes;
- the Lang / NWTexture packs of every language rebuild to the same bytes;
- every texture in them and in Effect/main/EUR_*.bctez decodes, and the uncompressed
  formats encode back to the same pixel bytes (ETC1 is lossy: only its size is checked);
- BLZ: our compressor's output decompresses to the input and the game's in-place reader
  never overtakes the writer - on the fonts and the English packs, or with --all-blz on
  every *z file in the romfs (a few minutes).
Exit 1 after listing failures.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import bcfnt  # noqa: E402
import blz  # noqa: E402
import cgfx  # noqa: E402
import langpack  # noqa: E402
import msbt  # noqa: E402
from extract import MESSAGES, romfs  # noqa: E402

LANGS = ("en", "fr", "de", "es", "it")
PACKS = ("Lang", "NWTexture")
FONTS = ("Font/pop_120px.bcfnz", "Font/pop_240px.bcfnz")


def check_textures(name: str, data: bytes, failures: list[str]) -> int:
    count = 0
    for tex in cgfx.textures(data):
        img = cgfx.read(data, tex)
        top = data[tex.offset : tex.offset + cgfx.data_size(tex)]
        encoded = cgfx.encode_pixels(tex, img) if tex.format not in (cgfx.ETC1, cgfx.ETC1A4) else top
        if len(encoded) != len(top) or (tex.format not in (cgfx.ETC1, cgfx.ETC1A4) and encoded != top):
            failures.append(f"CGFX {name}/{tex.name} ({tex.format_name})")
        count += 1
    return count


def check_blz(name: str, plain: bytes, failures: list[str]) -> None:
    packed = blz.compress(plain)
    if blz.decompress(packed) != plain:
        failures.append(f"BLZ {name}")


def main() -> None:
    failures: list[str] = []
    messages = sorted((romfs() / MESSAGES).rglob("*.msbt"))
    for path in messages:
        data = path.read_bytes()
        if msbt.build(msbt.parse(data)) != data:
            failures.append(f"MSBT {path.relative_to(romfs())}")

    for rel in FONTS:
        plain = blz.decompress((romfs() / rel).read_bytes())
        if bcfnt.build(bcfnt.parse(plain)) != plain:
            failures.append(f"BCFNT {rel}")
        check_blz(rel, plain, failures)

    textures = 0
    for folder in PACKS:
        for lang in LANGS:
            entries = langpack.load(romfs() / folder, lang)
            info, data = langpack.build(entries)
            if (info, data) != ((romfs() / folder / f"EUR_{lang}_info.bin").read_bytes(),
                                (romfs() / folder / f"EUR_{lang}.bin").read_bytes()):
                failures.append(f"PACK {folder}/EUR_{lang}")
            if lang != "en":
                continue
            for e in entries:
                plain = e.cgfx()
                textures += check_textures(f"{folder}/{e.name}", plain, failures)
                if folder == "Lang":
                    check_blz(f"{folder}/{e.name}", plain, failures)
    for lang in LANGS:
        rel = f"Effect/main/EUR_{lang}.bctez"
        textures += check_textures(rel, blz.decompress((romfs() / rel).read_bytes()), failures)

    blz_files = 0
    if "--all-blz" in sys.argv:
        for path in sorted(romfs().rglob("*z")):
            if path.is_file() and path.suffix.endswith("z"):
                check_blz(str(path.relative_to(romfs())), blz.decompress(path.read_bytes()), failures)
                blz_files += 1

    print(f"{len(messages)} msbt, {len(FONTS)} fonts, {len(PACKS) * len(LANGS)} packs, {textures} textures"
          + (f", {blz_files} BLZ files" if blz_files else "") + " round-tripped")
    for failure in failures:
        print("FAIL", failure)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
