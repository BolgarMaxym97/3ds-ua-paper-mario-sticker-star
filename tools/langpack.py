"""The per-language picture packs: romfs/Lang/EUR_<lang>.bin and romfs/NWTexture/EUR_<lang>.bin.

Each pack is two files. `EUR_<lang>.bin` is the BLZ-compressed CGFX files laid end to end;
`EUR_<lang>_info.bin` indexes them:

    u32 count
    count x (u32 name offset, u32 data offset, u32 buffer size, u32 data size)
    names, null-terminated; name offsets are from the end of the table

The data offsets run on without gaps, and the buffer size is the decompressed CGFX rounded
up to 0x80 - what the game allocates before it decompresses the entry in place. Entries
keep their order; `build(parse(...)) == (info, data)` byte for byte.
"""

from __future__ import annotations

import struct
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import blz  # noqa: E402

ENTRY = 16
BUFFER_ALIGN = 0x80


@dataclass
class Entry:
    name: str
    buffer_size: int
    data: bytes  # BLZ-compressed CGFX

    def cgfx(self) -> bytes:
        return blz.decompress(self.data)

    def replace(self, cgfx: bytes) -> None:
        self.data = blz.compress(cgfx)
        self.buffer_size = -(-len(cgfx) // BUFFER_ALIGN) * BUFFER_ALIGN


def parse(info: bytes, data: bytes) -> list[Entry]:
    count = struct.unpack_from("<I", info)[0]
    names = 4 + count * ENTRY
    out = []
    for i in range(count):
        name_at, offset, buffer_size, size = struct.unpack_from("<4I", info, 4 + i * ENTRY)
        start = names + name_at
        out.append(Entry(info[start : info.index(b"\0", start)].decode(), buffer_size, data[offset : offset + size]))
    return out


def build(entries: list[Entry]) -> tuple[bytes, bytes]:
    table = bytearray(struct.pack("<I", len(entries)))
    names = bytearray()
    data = bytearray()
    for e in entries:
        table += struct.pack("<4I", len(names), len(data), e.buffer_size, len(e.data))
        names += e.name.encode() + b"\0"
        data += e.data
    return bytes(table + names), bytes(data)


def load(folder: Path, lang: str = "en") -> list[Entry]:
    return parse((folder / f"EUR_{lang}_info.bin").read_bytes(), (folder / f"EUR_{lang}.bin").read_bytes())
