"""CGFX textures: list the images in a CGFX file, read them as RGBA and write them back.

    .venv/bin/python tools/cgfx.py decode <in.cgfx> <out_dir>    # every texture -> <name>.png

Sticker Star's localised pictures (romfs/Lang, romfs/NWTexture, Effect/main/EUR_*.bctez) are
texture-only CGFX files. Layout, as far as it matters here (offsets are relative to the field
that holds them, little-endian):

    header 0x14: "CGFX" BOM u16 headerSize u16 revision u32 fileSize u32 numBlocks u32
    DATA: "DATA" size u32, then 16 (count u32, dict offset) pairs; pair 1 is the textures
    DICT: "DICT" size u32 count u32, root node 0x10, then count x 0x10 nodes
          (refBit u32, left u16, right u16, name offset, data offset)
    TXOB: type u32 (0x20000011 = image texture) "TXOB" revision u32 name offset, 2 x u32,
          height u32 width u32 glFormat u32 glType u32 mipmaps u32, 2 x u32, format u32 (PICA),
          then the image: height u32 width u32 size u32 data offset ...

The pixel data sits in the IMAG block. Formats are the PICA ones in 8x8 tiles, Z order;
see `decode_pixels` / `encode_pixels`. Writing a texture only replaces its pixel bytes, so
the image keeps its size and format and the rest of the file stays byte-identical.
"""

from __future__ import annotations

import struct
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

TEXTURES = 1
IMAGE_TEXTURE = 0x20000011
FORMAT_NAMES = {
    0: "RGBA8", 1: "RGB8", 2: "RGBA5551", 3: "RGB565", 4: "RGBA4", 5: "LA8", 6: "HILO8",
    7: "L8", 8: "A8", 9: "LA4", 10: "L4", 11: "A4", 12: "ETC1", 13: "ETC1A4",
}


@dataclass
class Texture:
    name: str
    width: int
    height: int
    format: int
    mipmaps: int
    offset: int  # of the pixel data in the file
    size: int  # of the pixel data, all mip levels

    @property
    def format_name(self) -> str:
        return FORMAT_NAMES.get(self.format, f"?{self.format}")


def _rel(data: bytes, at: int) -> int:
    return at + struct.unpack_from("<I", data, at)[0]


def _cstr(data: bytes, at: int) -> str:
    return data[at : data.index(b"\0", at)].decode()


def textures(data: bytes) -> list[Texture]:
    if data[:4] != b"CGFX":
        raise ValueError(f"not a CGFX file: {data[:4]!r}")
    header_size = struct.unpack_from("<H", data, 6)[0]
    if data[header_size : header_size + 4] != b"DATA":
        raise ValueError("CGFX without a DATA block")
    pair = header_size + 8 + TEXTURES * 8
    count = struct.unpack_from("<I", data, pair)[0]
    if not count:
        return []
    dict_at = _rel(data, pair + 4)
    if data[dict_at : dict_at + 4] != b"DICT":
        raise ValueError("texture dictionary missing")
    out = []
    for i in range(count):
        node = dict_at + 0x1C + i * 0x10
        txob = _rel(data, node + 12)
        if struct.unpack_from("<I", data, txob)[0] != IMAGE_TEXTURE or data[txob + 4 : txob + 8] != b"TXOB":
            raise ValueError(f"texture {i}: not an image texture")
        name = _cstr(data, _rel(data, txob + 0x0C))
        height, width = struct.unpack_from("<II", data, txob + 0x18)
        mipmaps = struct.unpack_from("<I", data, txob + 0x28)[0]
        fmt = struct.unpack_from("<I", data, txob + 0x34)[0]
        image = txob + 0x3C
        size = struct.unpack_from("<I", data, image + 8)[0]
        out.append(Texture(name, width, height, fmt, mipmaps, _rel(data, image + 12), size))
    return out


# --- pixels ---------------------------------------------------------------------------

BITS = {0: 32, 1: 24, 2: 16, 3: 16, 4: 16, 5: 16, 6: 16, 7: 8, 8: 8, 9: 8, 10: 4, 11: 4, 12: 4, 13: 8}
ETC1, ETC1A4 = 12, 13
TABLES = (
    (2, 8), (5, 17), (9, 29), (13, 42), (18, 60), (24, 80), (33, 106), (47, 183),
)


def data_size(tex: Texture) -> int:
    """Bytes of the top mip level."""
    return tex.width * tex.height * BITS[tex.format] // 8


def _morton() -> np.ndarray:
    i = np.arange(64)
    x = (i & 1) | ((i >> 1) & 2) | ((i >> 2) & 4)
    y = ((i >> 1) & 1) | ((i >> 2) & 2) | ((i >> 3) & 4)
    return y * 8 + x


MORTON = _morton()


def _untile(values: np.ndarray, width: int, height: int) -> np.ndarray:
    """Per-pixel values in storage order (8x8 tiles, Z order) -> (height, width, ...) rows.
    These CGFX images are stored top row first (checked on the Lang pictures)."""
    tail = values.shape[1:]
    tiles = values.reshape(height // 8, width // 8, 64, *tail)
    out = np.empty((height // 8, width // 8, 64, *tail), values.dtype)
    out[:, :, MORTON] = tiles
    out = out.reshape(height // 8, width // 8, 8, 8, *tail).swapaxes(1, 2).reshape(height, width, *tail)
    return out


def _tile(rows: np.ndarray) -> np.ndarray:
    height, width = rows.shape[:2]
    tail = rows.shape[2:]
    tiles = rows.reshape(height // 8, 8, width // 8, 8, *tail).swapaxes(1, 2).reshape(height // 8, width // 8, 64, *tail)
    return tiles[:, :, MORTON].reshape(height * width, *tail)


def _scale(v: np.ndarray, bits: int) -> np.ndarray:
    """n-bit channel -> 8 bits, as the GPU expands it."""
    return (v.astype(np.uint32) * 255 // ((1 << bits) - 1)).astype(np.uint8)


def _quant(v: np.ndarray, bits: int) -> np.ndarray:
    return np.round(v.astype(np.float64) * ((1 << bits) - 1) / 255).astype(np.uint32)


def decode_pixels(tex: Texture, raw: bytes) -> Image.Image:
    w, h, f = tex.width, tex.height, tex.format
    if f in (ETC1, ETC1A4):
        return _decode_etc(raw, w, h, f == ETC1A4)
    b = np.frombuffer(raw[: data_size(tex)], np.uint8)
    n = w * h
    rgba = np.zeros((n, 4), np.uint8)
    rgba[:, 3] = 255
    if f == 0:  # RGBA8, stored A B G R
        px = b.reshape(n, 4)
        rgba[:] = px[:, ::-1]
    elif f == 1:  # RGB8, stored B G R
        px = b.reshape(n, 3)
        rgba[:, :3] = px[:, ::-1]
    elif f in (2, 3, 4):
        v = b.view("<u2").astype(np.uint32)
        if f == 2:  # RGBA5551
            rgba[:, 0], rgba[:, 1], rgba[:, 2] = (_scale(v >> s & 31, 5) for s in (11, 6, 1))
            rgba[:, 3] = (v & 1) * 255
        elif f == 3:  # RGB565
            rgba[:, 0], rgba[:, 1], rgba[:, 2] = _scale(v >> 11 & 31, 5), _scale(v >> 5 & 63, 6), _scale(v & 31, 5)
        else:  # RGBA4
            rgba[:, 0], rgba[:, 1], rgba[:, 2], rgba[:, 3] = (_scale(v >> s & 15, 4) for s in (12, 8, 4, 0))
    elif f == 5:  # LA8, stored A L
        px = b.reshape(n, 2)
        rgba[:, :3] = px[:, 1:2]
        rgba[:, 3] = px[:, 0]
    elif f == 7:  # L8
        rgba[:, :3] = b[:, None]
    elif f == 8:  # A8 - white with alpha
        rgba[:, :3] = 255
        rgba[:, 3] = b
    elif f == 9:  # LA4: L high nibble, A low
        rgba[:, :3] = _scale(b >> 4, 4)[:, None]
        rgba[:, 3] = _scale(b & 15, 4)
    elif f in (10, 11):  # L4 / A4, low nibble first
        nib = np.stack([b & 15, b >> 4], 1).reshape(n)
        if f == 10:
            rgba[:, :3] = _scale(nib, 4)[:, None]
        else:
            rgba[:, :3] = 255
            rgba[:, 3] = _scale(nib, 4)
    else:
        raise ValueError(f"{tex.name}: format {tex.format_name} not supported")
    return Image.fromarray(_untile(rgba, w, h), "RGBA")


def encode_pixels(tex: Texture, img: Image.Image) -> bytes:
    """The top mip level of `tex` from `img` (same size)."""
    img = img.convert("RGBA")
    if img.size != (tex.width, tex.height):
        raise ValueError(f"{tex.name}: image is {img.size}, texture is {(tex.width, tex.height)}")
    f = tex.format
    if f in (ETC1, ETC1A4):
        return _encode_etc(img, f == ETC1A4)
    px = _tile(np.asarray(img)).astype(np.uint32)
    r, g, b_, a = px[:, 0], px[:, 1], px[:, 2], px[:, 3]
    if f == 0:
        out = np.stack([a, b_, g, r], 1).astype(np.uint8)
    elif f == 1:
        out = np.stack([b_, g, r], 1).astype(np.uint8)
    elif f == 2:
        out = (_quant(r, 5) << 11 | _quant(g, 5) << 6 | _quant(b_, 5) << 1 | (a >= 128)).astype("<u2")
    elif f == 3:
        out = (_quant(r, 5) << 11 | _quant(g, 6) << 5 | _quant(b_, 5)).astype("<u2")
    elif f == 4:
        out = (_quant(r, 4) << 12 | _quant(g, 4) << 8 | _quant(b_, 4) << 4 | _quant(a, 4)).astype("<u2")
    elif f == 5:
        out = np.stack([a, r], 1).astype(np.uint8)
    elif f == 7:
        out = r.astype(np.uint8)
    elif f == 8:
        out = a.astype(np.uint8)
    elif f == 9:
        out = (_quant(r, 4) << 4 | _quant(a, 4)).astype(np.uint8)
    elif f in (10, 11):
        nib = _quant(r if f == 10 else a, 4)
        out = (nib[0::2] | nib[1::2] << 4).astype(np.uint8)
    else:
        raise ValueError(f"{tex.name}: format {tex.format_name} not supported")
    return out.tobytes()


def read(data: bytes, tex: Texture) -> Image.Image:
    return decode_pixels(tex, data[tex.offset : tex.offset + tex.size])


def write(data: bytes, name: str, img: Image.Image) -> bytes:
    """`data` with texture `name` replaced by `img`; mip levels below the top one are
    regenerated from it."""
    tex = next(t for t in textures(data) if t.name == name)
    raw = bytearray()
    w, h, level = tex.width, tex.height, img
    for _ in range(tex.mipmaps):
        mip = Texture(tex.name, w, h, tex.format, 1, 0, 0)
        raw += encode_pixels(mip, level)
        w, h = w // 2, h // 2
        level = level.resize((w, h), Image.Resampling.BOX) if w and h else level
    if len(raw) != tex.size:
        raise ValueError(f"{name}: encoded {len(raw)} bytes, texture holds {tex.size}")
    out = bytearray(data)
    out[tex.offset : tex.offset + tex.size] = raw
    return bytes(out)


# --- ETC1 (from the ALBW project's bflim.py) -------------------------------------------


def _clamp(v: int) -> int:
    return 0 if v < 0 else 255 if v > 255 else v


def _block_colors(word: int) -> list[tuple[int, int, int]]:
    """The 16 colours of one ETC1 block, index x * 4 + y."""
    flip = (word >> 32) & 1
    diff = (word >> 33) & 1
    tables = ((word >> 37) & 7, (word >> 34) & 7)
    if diff:
        base = []
        for shift in (59, 51, 43):
            c = (word >> shift) & 0x1F
            d = (word >> (shift - 3)) & 7
            d = d - 8 if d >= 4 else d
            base.append((c, _clamp(c + d)))
        c1 = tuple((c << 3) | (c >> 2) for c, _ in base)
        c2 = tuple((c << 3) | (c >> 2) for _, c in base)
    else:
        c1 = tuple((((word >> s) & 0xF) * 17) for s in (60, 52, 44))
        c2 = tuple((((word >> s) & 0xF) * 17) for s in (56, 48, 40))
    out = []
    for x in range(4):
        for y in range(4):
            i = x * 4 + y
            second = (y >= 2) if flip else (x >= 2)
            base = c2 if second else c1
            table = TABLES[tables[1] if second else tables[0]]
            msb = (word >> (16 + i)) & 1
            lsb = (word >> i) & 1
            mod = (table[lsb] if not msb else -table[lsb])
            out.append(tuple(_clamp(v + mod) for v in base))
    return out


def _block_order(width: int, height: int):
    """(x, y) of each 4x4 block in storage order: 8x8 tiles, 2x2 blocks in Z order."""
    for ty in range(0, height, 8):
        for tx in range(0, width, 8):
            for by, bx in ((0, 0), (0, 4), (4, 0), (4, 4)):
                yield tx + bx, ty + by


def _decode_etc(raw: bytes, width: int, height: int, alpha4: bool) -> Image.Image:
    img = Image.new("RGBA", (width, height))
    px = img.load()
    pos = 0
    for x0, y0 in _block_order(width, height):
        alpha = None
        if alpha4:
            alpha = struct.unpack_from("<Q", raw, pos)[0]
            pos += 8
        word = struct.unpack_from("<Q", raw, pos)[0]
        pos += 8
        for i, rgb in enumerate(_block_colors(word)):
            x, y = x0 + i // 4, y0 + i % 4
            a = ((alpha >> (i * 4)) & 0xF) * 17 if alpha is not None else 255
            px[x, y] = (*rgb, a)
    return img


def _encode_block(pixels: list[tuple[int, int, int]], weights: list[int]) -> int:
    """Best individual-mode ETC1 block over both flips and all tables (pixels x * 4 + y).
    Pixels are weighted by their alpha, so fully transparent ones do not steer the colour."""
    best_err, best_word = None, 0
    for flip in (0, 1):
        halves = ([], [])
        for i in range(16):
            x, y = divmod(i, 4)
            halves[(y >= 2) if flip else (x >= 2)].append(i)
        word = flip << 32
        total = 0
        for half, idx in enumerate(halves):
            weight = sum(weights[i] for i in idx) or 1
            avg = [sum(pixels[i][c] * weights[i] for i in idx) / weight for c in range(3)]
            base4 = [min(15, max(0, round(v / 17))) for v in avg]
            base = [b * 17 for b in base4]
            h_best = None
            for t, table in enumerate(TABLES):
                mods = (table[0], table[1], -table[0], -table[1])
                err, sel = 0, []
                for i in idx:
                    p = pixels[i]
                    choice = min(range(4), key=lambda m: sum(
                        (_clamp(base[c] + mods[m]) - p[c]) ** 2 for c in range(3)))
                    err += weights[i] * sum((_clamp(base[c] + mods[choice]) - p[c]) ** 2 for c in range(3))
                    sel.append((i, choice))
                if h_best is None or err < h_best[0]:
                    h_best = (err, t, sel)
            err, t, sel = h_best
            total += err
            shifts = (60, 52, 44) if half == 0 else (56, 48, 40)
            for s, b in zip(shifts, base4):
                word |= b << s
            word |= t << (37 if half == 0 else 34)
            for i, m in sel:  # 0: +small, 1: +large, 2: -small, 3: -large
                word |= (m & 1) << i
                word |= (m >> 1) << (16 + i)
        if best_err is None or total < best_err:
            best_err, best_word = total, word
    return best_word


def _encode_etc(img: Image.Image, alpha4: bool) -> bytes:
    px = img.load()
    out = bytearray()
    for x0, y0 in _block_order(*img.size):
        block = [px[x0 + i // 4, y0 + i % 4] for i in range(16)]
        if alpha4:
            alpha = 0
            for i, p in enumerate(block):
                alpha |= (round(p[3] / 17) & 0xF) << (i * 4)
            out += struct.pack("<Q", alpha)
        weights = [p[3] if alpha4 else 255 for p in block]
        out += struct.pack("<Q", _encode_block([p[:3] for p in block], weights))
    return bytes(out)


def main() -> None:
    command, *args = sys.argv[1:]
    if command == "decode":
        data = Path(args[0]).read_bytes()
        out = Path(args[1])
        out.mkdir(parents=True, exist_ok=True)
        for tex in textures(data):
            read(data, tex).save(out / f"{tex.name}.png")
            print(f"{tex.name}: {tex.width}x{tex.height} {tex.format_name}")
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
