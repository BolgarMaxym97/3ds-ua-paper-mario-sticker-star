"""Draw the Ukrainian alphabet for the game's two fonts.

    .venv/bin/python tools/glyphs.py     # writes src/glyphs/pop_<size>/*.png + metrics.json,
                                         # src/glyphs/aliases.json, work/screens/03-fonts/glyphs-*.png

Sticker Star has no Cyrillic. Both fonts (pop_120px, pop_240px) are the same hand-drawn
"pop" face: one round-ended monoline stroke, alpha only (A4), drawn twice - pop_240px at
24x29 cells, pop_120px at half that. So every new letter is described once, as strokes in
pop_240px pixel coordinates, and rendered at both sizes with the stroke width measured off
the font's stems:

    aliases     А В Е К М Н О Р С Т Х І Ї З ʼ / а е і ї о р с х - the Latin (or digit 3,
                apostrophe) glyph under the Cyrillic code point (aliases.json; no new cells)
    from Latin  Я (R mirrored), Є є (C c + a bar); the font's y reads as ч, so у is drawn
    drawn       the rest, from lines and elliptic arcs on the font's grid

The PNGs are committed; the build needs them and the user's own romfs only.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
import bcfnt  # noqa: E402
import blz  # noqa: E402
from extract import ROOT, romfs  # noqa: E402

OUT = ROOT / "src/glyphs"
SCREENS = ROOT / "work/screens/03-fonts"
SS = 8  # supersampling per pixel side

# name: (scale from pop_240px coordinates, stroke width in its own pixels, left bearing)
SIZES = {"pop_240px": (1.0, 3.4, 1), "pop_120px": (0.5, 1.9, 0)}

# Small letters with three bars stacked in the x-height (в з) or many crossing strokes (ж)
# close up at pop_120px, where the x-height is 6 px: the font's own e and s thin their
# horizontal strokes there, these take a thinner pen.
THIN = {"pop_120px": ("взж", 0.8)}

# Centre lines in pop_240px cell rows: the ink of H spans rows 7-24, of n 11-24, so with the
# stroke's half width inside: cap line, x-height, baseline, descender.
CAP, XH, BASE, DESC = 8.8, 13.6, 22.4, 26.8

ALIASES = {
    "А": "A", "В": "B", "Е": "E", "К": "K", "М": "M", "Н": "H", "О": "O", "Р": "P", "С": "C",
    "Т": "T", "Х": "X", "І": "I", "Ї": "Ï", "З": "3", "а": "a", "е": "e", "і": "i", "ї": "ï",
    "о": "o", "р": "p", "с": "c", "х": "x", "ʼ": "'",
}

PREVIEW = [
    "УКРАЇНСЬКА: ЄДИНИЙ ҐАНОК, ЖУК, ЩЕ ФІЛЬМ",
    "АБВГҐДЕЄЖЗИІЇЙКЛМНОПРСТУФХЦЧШЩЬЮЯ",
    "абвгґдеєжзиіїйклмнопрстуфхцчшщьюя",
    "Привіт, Маріо! Королівські наліпки.",
    "Обʼєднаймося — знайди їх усі! Щастя.",
    "Гриб, жаба, цвях, ґудзик, ящірка, юшка.",
]


# --- strokes ------------------------------------------------------------------------------

def arc(cx: float, cy: float, rx: float, ry: float, a0: float, a1: float, n: int = 24) -> list:
    """Points along an ellipse, angles in degrees, 0 = right, 90 = down (screen y)."""
    return [
        (cx + rx * math.cos(math.radians(a)), cy + ry * math.sin(math.radians(a)))
        for a in np.linspace(a0, a1, n)
    ]


def stem(x: float, top: float, bottom: float) -> list:
    return [(x, top), (x, bottom)]


def bowl(x: float, top: float, bottom: float, right: float) -> list:
    """A closed P-like bowl hanging off a stem at x: straight top and bottom, round right."""
    r = (bottom - top) / 2
    return [(x, top)] + arc(right - r, top + r, r, r, -90, 90) + [(x, bottom)]


def breve(cx: float, top: float) -> list:
    return arc(cx, top, 3.4, 2.6, 15, 165)


def oval(cx: float, cy: float, rx: float, ry: float) -> list:
    return arc(cx, cy, rx, ry, 0, 360, 40)


def letter_d(left: float, right: float, top: float, bottom: float) -> list:
    """Д / д: a leg curving down from the bar, a stem, a foot bar with two descenders."""
    inner = left + (right - left) * 0.3
    return [
        [(inner, top), (right, top), (right, bottom)],
        [(inner, top), (inner - 0.3, top + (bottom - top) * 0.55), (left + 1.4, bottom)],
        [(left - 1, bottom + (DESC - BASE) * 0.95), (left - 1, bottom), (right + 1.6, bottom),
         (right + 1.6, bottom + (DESC - BASE) * 0.95)],
    ]


def letter_zh(left: float, right: float, top: float, bottom: float) -> list:
    mid, cx = (top + bottom) / 2, (left + right) / 2
    return [
        stem(cx, top, bottom),
        [(left, top), (left + 1.2, mid - 1.5), (cx - 1.5, mid), (cx, mid)],
        [(right, top), (right - 1.2, mid - 1.5), (cx + 1.5, mid), (cx, mid)],
        [(cx - 1.5, mid), (left, bottom)],
        [(cx + 1.5, mid), (right, bottom)],
    ]


def letter_l(left: float, right: float, top: float, bottom: float) -> list:
    inner = left + (right - left) * 0.35
    return [
        [(inner, top), (right, top), (right, bottom)],
        [(inner, top), (inner - 0.6, top + (bottom - top) * 0.6), (left + 1.6, bottom),
         (left, bottom - 0.6)],
    ]


def letter_ch(left: float, right: float, top: float, bottom: float) -> list:
    mid = top + (bottom - top) * 0.55
    r = (right - left) * 0.45
    return [
        stem(right, top, bottom),
        [(left, top)] + arc(left + r, mid - r * 0.8, r, r * 0.8, 180, 90) + [(right, mid)],
    ]


def letter_sh(left: float, right: float, top: float, bottom: float, tail: bool) -> list:
    cx = (left + right) / 2
    out = [stem(left, top, bottom), stem(cx, top, bottom), [(right, top), (right, bottom)],
           [(left, bottom), (right + (1.6 if tail else 0), bottom)]]
    if tail:
        out.append(stem(right + 1.6, bottom, bottom + (DESC - BASE) * 0.95))
    return out


def letter_ts(left: float, right: float, top: float, bottom: float) -> list:
    return [stem(left, top, bottom), stem(right, top, bottom),
            [(left, bottom), (right + 1.6, bottom), (right + 1.6, bottom + (DESC - BASE) * 0.95)]]


def letter_soft(left: float, right: float, top: float, bottom: float, roof: float | None = None) -> list:
    mid = top + (bottom - top) * 0.45
    out = [stem(left, top, bottom), bowl(left, mid, bottom, right)]
    if roof is not None:
        out.append([(left, top), (roof, top)])
    return out


def letter_yu(left: float, right: float, top: float, bottom: float) -> list:
    mid = (top + bottom) / 2
    rx = (right - left) * 0.3
    cx = right - rx
    return [stem(left, top, bottom), [(left, mid), (cx - rx, mid)],
            oval(cx, mid, rx, (bottom - top) / 2)]


def letter_f(cx: float, rx: float, top: float, bottom: float, oy: float, ry: float) -> list:
    return [stem(cx, top, bottom), oval(cx, oy, rx, ry)]


def letter_u(left: float, right: float, top: float, bottom: float) -> list:
    """Cyrillic У: a short left arm meeting a long right one that runs down to the baseline."""
    meet_y = top + (bottom - top) * 0.62
    meet_x = left + (right - left) * 0.5
    return [
        [(left, top), (left + 1.5, meet_y - 2.2), (meet_x, meet_y)],
        [(right, top), (right - 0.6, top + 2.5), (meet_x + 1.0, meet_y - 0.5), (left + 2.0, bottom)],
    ]


def letter_z(left: float, right: float, top: float, bottom: float) -> list:
    """з: two open bowls, as the digit 3 at the x-height."""
    mid = (top + bottom) / 2
    r1, r2 = (mid - top) / 2, (bottom - mid) / 2
    return [
        [(left, top + 0.8)] + arc(right - r1 - 0.8, top + r1, r1 + 0.4, r1, -100, 90) + [(left + 3, mid)],
        [(left + 3, mid)] + arc(right - r2, mid + r2, r2 + 0.4, r2, -90, 100) + [(left, bottom - 0.6)],
    ]


def letter_v(left: float, right: float, top: float, bottom: float) -> list:
    mid = top + (bottom - top) * 0.47
    return [stem(left, top, bottom), bowl(left, top, mid, right - 1.2), bowl(left, mid, bottom, right)]


def letter_ya(left: float, right: float, top: float, bottom: float) -> list:
    mid = top + (bottom - top) * 0.55
    r = (mid - top) / 2
    return [
        stem(right, top, bottom),
        [(right, top)] + arc(left + r, top + r, r, r, 270, 90) + [(right, mid)],
        [(left + r + 1.5, mid), (left, bottom)],
    ]


def letter_be(left: float, right: float, top: float, bottom: float) -> list:
    """б: a round bowl with a neck rising from its left side to a flag on the cap line."""
    ry = (bottom - XH) / 2 + 0.4
    rx = (right - left) / 2
    cx, cy = left + rx, bottom - ry
    return [
        oval(cx, cy, rx, ry),
        [(left, cy)] + [(left + 0.2, cy - 3.5), (left + 1.6, top + 3.0), (left + 4.5, top + 0.6),
                        (right + 0.4, top)],
    ]


DRAWN = {
    # capitals: stems on x = 2 like H, cap line to baseline
    "Б": lambda: letter_soft(2, 14.5, CAP, BASE, roof=14.5),
    "Г": lambda: [stem(2, CAP, BASE), [(2, CAP), (13, CAP)]],
    "Ґ": lambda: [stem(2, CAP + 0.5, BASE), [(2, CAP + 0.5), (12.5, CAP + 0.5), (12.5, CAP - 3.4)]],
    "Д": lambda: letter_d(2.2, 15, CAP, BASE),
    "Ж": lambda: letter_zh(1.8, 19.5, CAP, BASE),
    "И": lambda: [stem(2, CAP, BASE), stem(15, CAP, BASE), [(15, CAP + 1), (2, BASE - 1)]],
    "Й": lambda: [stem(2, CAP + 0.6, BASE), stem(15, CAP + 0.6, BASE), [(15, CAP + 1.6), (2, BASE - 1)],
                  breve(8.5, CAP - 4.6)],
    "Л": lambda: letter_l(1.8, 14.5, CAP, BASE),
    "П": lambda: [stem(2, CAP, BASE), stem(14, CAP, BASE), [(2, CAP), (14, CAP)]],
    "У": lambda: letter_u(1.8, 15.5, CAP, BASE),
    "Ф": lambda: letter_f(9.5, 7.6, CAP - 1.6, BASE + 1.4, (CAP + BASE) / 2, 4.6),
    "Ц": lambda: letter_ts(2, 14, CAP, BASE),
    "Ч": lambda: letter_ch(1.8, 14, CAP, BASE),
    "Ш": lambda: letter_sh(2, 19, CAP, BASE, tail=False),
    "Щ": lambda: letter_sh(2, 17, CAP, BASE, tail=True),
    "Ь": lambda: letter_soft(2, 14, CAP, BASE),
    "Ю": lambda: letter_yu(2, 20, CAP, BASE),
    # small letters: x-height to baseline, stems on x = 2 like n
    "б": lambda: letter_be(1.8, 14.2, CAP, BASE),
    "в": lambda: letter_v(2, 13, XH, BASE),
    "г": lambda: [stem(2, XH, BASE), [(2, XH), (11, XH)]],
    "ґ": lambda: [stem(2, XH + 0.4, BASE), [(2, XH + 0.4), (10.8, XH + 0.4), (10.8, XH - 3.2)]],
    "д": lambda: letter_d(2.2, 13.5, XH, BASE),
    "ж": lambda: letter_zh(1.8, 17, XH, BASE),
    "з": lambda: letter_z(1.8, 12.5, XH, BASE),
    "и": lambda: [stem(2, XH, BASE), stem(13, XH, BASE), [(13, XH + 0.8), (2, BASE - 0.8)]],
    "й": lambda: [stem(2, XH, BASE), stem(13, XH, BASE), [(13, XH + 0.8), (2, BASE - 0.8)],
                  breve(7.5, XH - 5.4)],
    "к": lambda: [stem(2, XH, BASE), [(2, XH + 4.8), (5, XH + 4.8), (11.5, XH)],
                  [(5.8, XH + 4.6), (12, BASE)]],
    "л": lambda: letter_l(1.8, 13, XH, BASE),
    "м": lambda: [[(2, BASE), (2.6, XH), (9, BASE - 3.4), (15.4, XH), (16, BASE)]],
    "н": lambda: [stem(2, XH, BASE), stem(13, XH, BASE), [(2, (XH + BASE) / 2), (13, (XH + BASE) / 2)]],
    "п": lambda: [stem(2, XH, BASE), stem(13, XH, BASE), [(2, XH), (13, XH)]],
    "т": lambda: [[(0.8, XH), (13.2, XH)], stem(7, XH, BASE)],
    "у": lambda: [[(1.8, XH), (7.4, BASE - 0.4)], [(13.2, XH), (8.2, BASE), (5.6, DESC - 0.6), (3, DESC)]],
    "ф": lambda: letter_f(8.6, 6.8, CAP, DESC, (XH + BASE) / 2, 4.3),
    "ц": lambda: letter_ts(2, 12.5, XH, BASE),
    "ч": lambda: letter_ch(1.8, 12.5, XH, BASE),
    "ш": lambda: letter_sh(2, 18, XH, BASE, tail=False),
    "щ": lambda: letter_sh(2, 16.5, XH, BASE, tail=True),
    "ь": lambda: letter_soft(2, 12.5, XH, BASE),
    "ю": lambda: letter_yu(2, 18.5, XH, BASE),
    "я": lambda: letter_ya(1.8, 12.5, XH, BASE),
}

# letters whose open side leaves a gap before the next one: no space after the ink, as the
# font's own Y and V
TIGHT = "У"

# letters made from a glyph of the font itself: (source, mirror, extra strokes)
FROM_FONT = {
    "Я": ("R", True, lambda: []),
    "Є": ("C", False, lambda: [[(2.2, (CAP + BASE) / 2), (11, (CAP + BASE) / 2)]]),
    "є": ("c", False, lambda: [[(2.2, (XH + BASE) / 2 - 0.2), (9.5, (XH + BASE) / 2 - 0.2)]]),
}


def render(strokes: list, size: str, char: str = "") -> np.ndarray:
    """Alpha 0..1 of the strokes on one cell, supersampled."""
    font = SOURCE[size]
    scale, width, _ = SIZES[size]
    thin, factor = THIN.get(size, ("", 1.0))
    if char and char in thin:
        width *= factor
    cw, ch = bcfnt.cell_size(font)
    ys, xs = np.mgrid[0 : ch * SS, 0 : cw * SS]
    px, py = (xs + 0.5) / SS, (ys + 0.5) / SS
    dist = np.full(px.shape, np.inf)
    for points in strokes:
        pts = [(x * scale, y * scale) for x, y in points]
        for (xa, ya), (xb, yb) in zip(pts, pts[1:]):
            dx, dy = xb - xa, yb - ya
            k = np.clip(((px - xa) * dx + (py - ya) * dy) / max(dx * dx + dy * dy, 1e-9), 0, 1)
            dist = np.minimum(dist, np.hypot(px - (xa + k * dx), py - (ya + k * dy)))
    cover = (dist <= width / 2).reshape(ch, SS, cw, SS).mean(axis=(1, 3))
    return cover


def font_alpha(size: str, char: str, mirror: bool) -> tuple[np.ndarray, int]:
    """A glyph of the font as alpha 0..1, its ink moved to column 0; and its ink width."""
    font = SOURCE[size]
    rows = np.array(bcfnt.glyph_rows(font, ord(char)), dtype=float) / 15
    width = font.widths[font.cmap[ord(char)]][1]
    ink = rows[:, :width]
    if mirror:
        ink = ink[:, ::-1]
    out = np.zeros_like(rows)
    out[:, :width] = ink
    return out, width


def make(size: str, char: str) -> tuple[np.ndarray, tuple[int, int, int]]:
    left = SIZES[size][2]
    if char in FROM_FONT:
        source, mirror, extra = FROM_FONT[char]
        alpha, _ = font_alpha(size, source, mirror)
        alpha = np.maximum(alpha, render(extra(), size))
        if char in "Єє":  # keep the font's own bearings for the letter it was made of
            left = SOURCE[size].widths[SOURCE[size].cmap[ord(source)]][0]
    else:
        alpha = render(DRAWN[char](), size, char)
    a4 = np.rint(alpha * 15).astype(int)
    cols = np.where(a4.any(axis=0))[0]
    a4 = np.roll(a4, -int(cols[0]), axis=1)
    glyph_width = int(cols[-1] - cols[0] + 1)
    return a4, (left, glyph_width, left + glyph_width + (0 if char in TIGHT else 1))


def load_source() -> dict[str, bcfnt.Font]:
    return {
        name: bcfnt.parse(blz.decompress((romfs() / f"Font/{name}.bcfnz").read_bytes()))
        for name in SIZES
    }


SOURCE: dict[str, bcfnt.Font] = {}


def main() -> None:
    SOURCE.update(load_source())
    chars = sorted(set(DRAWN) | set(FROM_FONT))
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "aliases.json").write_text(json.dumps(ALIASES, ensure_ascii=False, indent=2) + "\n")
    SCREENS.mkdir(parents=True, exist_ok=True)
    for size in SIZES:
        folder = OUT / size
        folder.mkdir(exist_ok=True)
        metrics, glyphs = {}, {}
        for char in chars:
            a4, (left, glyph_width, char_width) = make(size, char)
            key = f"{ord(char):04X}"
            Image.fromarray((a4 * 17).astype(np.uint8), "L").save(folder / f"{key}.png")
            metrics[key] = {"left": left, "glyph_width": glyph_width, "char_width": char_width}
            glyphs[ord(char)] = (a4, left, char_width)
        (folder / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n")
        preview(size, glyphs, SCREENS / f"glyphs-{size}.png")
        print(f"{folder.relative_to(ROOT)}: {len(metrics)} glyphs, {len(ALIASES)} aliases")


def preview(size: str, glyphs: dict, path: Path) -> None:
    """The preview lines set with the new letters and the font's own, white on black."""
    font = SOURCE[size]
    cw, ch = bcfnt.cell_size(font)

    def glyph(c: str) -> tuple[np.ndarray, int, int]:
        code = ord(ALIASES.get(c, c))
        if code in glyphs:
            return glyphs[code]
        index = font.cmap[code]
        left, _, char_width = font.widths[index]
        return np.array(bcfnt.glyph_rows(font, code)), left, char_width

    width = max(sum(glyph(c)[2] for c in line) for line in PREVIEW) + 8
    img = np.zeros((ch * len(PREVIEW), width), dtype=int)
    for n, line in enumerate(PREVIEW):
        x = 4
        for c in line:
            a4, left, char_width = glyph(c)
            region = img[n * ch : (n + 1) * ch, x + left : x + left + cw]
            np.maximum(region, a4[:, : region.shape[1]], out=region)
            x += char_width
    zoom = 4 if size == "pop_120px" else 2
    Image.fromarray((img * 17).astype(np.uint8), "L").resize(
        (width * zoom, img.shape[0] * zoom), Image.NEAREST
    ).save(path)


if __name__ == "__main__":
    main()
