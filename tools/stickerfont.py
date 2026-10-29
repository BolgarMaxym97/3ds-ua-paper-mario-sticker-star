"""Letter masks for the redrawn textures, in the game's own lettering styles.

Three styles, picked per word in tools/textures.py:

    chunky  the heavy hand-cut letters of the name cards, the status labels, Press START,
            BLOCK! and STICKER FEST: flared, slightly irregular strokes, capitals and small
            letters, every letter tilted and bouncing
    block   the same, wide and squat - NICE!, SHOP, STICKER FEST, PERFECT BONUS!
    paper   the cut-paper capitals of the battle banners (FIGHT!, GOAL!, PLAY BALL!):
            heavy strokes with square ends and bevelled corners, each letter tilted, nudged
            and scaled a little on its own, as if cut out with scissors and stuck down
    round   the same skeletons with round ends and joins - the bubbly capitals of
            GAME OVER, BLOCK!, CORRECT!, CLEAR!
    bouncy  round strokes, letters tilted and nudged like paper ones - the character name
            cards (Kersti, Mario) and the names on the quiz and status screens
    pop     the game's dialog font (pop_240px with the Ukrainian letters of src/glyphs),
            the hand-drawn lettering of the menus, buttons and bubbles

The capitals are described once, as centre lines on a grid whose cap height is 10 units
(y down, 0 = cap line, 10 = baseline; descenders reach 11); STYLES sets the stroke width,
the narrowing and the spacing.
"""

from __future__ import annotations

import json
import math
import random
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).parent))
import bcfnt  # noqa: E402
import blz  # noqa: E402
from extract import ROOT, romfs  # noqa: E402

T, B, M = 1.45, 8.55, 5.0  # centre lines of the top bar, the bottom bar, the middle bar

# letter: (advance width, [polyline, ...]); a polyline is a list of (x, y)
CAPS: dict[str, tuple[float, list]] = {
    "А": (7.6, [[(0.5, B), (3.0, T), (4.6, T), (7.1, B)], [(1.8, 7.0), (5.8, 7.0)]]),
    "Б": (6.8, [[(5.4, T), (1.4, T), (1.4, B), (4.3, B), (5.6, 7.5), (5.6, 5.6), (4.3, 4.4), (1.4, 4.4)]]),
    "В": (6.8, [[(1.4, M), (1.4, T), (4.0, T), (5.2, 2.4), (5.2, 3.6), (4.0, 4.7), (1.4, 4.7)],
                [(1.4, 4.7), (4.4, 4.7), (5.7, 5.8), (5.7, 7.5), (4.4, B), (1.4, B), (1.4, M)]]),
    "Г": (5.4, [[(1.4, B), (1.4, T), (5.0, T)]]),
    "Ґ": (5.6, [[(1.4, B), (1.4, T), (4.8, T), (4.8, -1.0)]]),
    "Д": (7.4, [[(0.8, 10.3), (0.8, B), (6.6, B), (6.6, 10.3)], [(5.4, B), (5.4, T), (2.4, T), (2.0, 6.0), (1.4, B)]]),
    "Е": (5.8, [[(5.2, T), (1.4, T), (1.4, B), (5.2, B)], [(1.4, M), (4.5, M)]]),
    "Є": (6.2, [[(5.4, 2.3), (4.4, T), (2.5, T), (1.4, 2.6), (1.4, 7.4), (2.5, B), (4.4, B), (5.4, 7.7)],
                [(1.4, M), (4.4, M)]]),
    "Ж": (8.6, [[(4.3, T), (4.3, B)], [(0.9, T), (2.0, 3.6), (3.1, M), (4.3, M), (5.5, M), (6.6, 3.6), (7.7, T)],
                [(3.1, M), (0.8, B)], [(5.5, M), (7.8, B)]]),
    "З": (6.4, [[(1.0, 2.3), (2.1, T), (4.2, T), (5.2, 2.4), (5.2, 3.8), (4.2, M), (2.8, M)],
                [(4.2, M), (5.4, 6.2), (5.4, 7.6), (4.4, B), (2.1, B), (1.0, 7.7)]]),
    "И": (6.6, [[(1.4, T), (1.4, B), (5.2, T), (5.2, B)]]),
    "Й": (6.6, [[(1.4, T), (1.4, B), (5.2, T), (5.2, B)], [(2.0, -2.2), (2.6, -0.9), (4.0, -0.9), (4.6, -2.2)]]),
    "І": (2.8, [[(1.4, T), (1.4, B)]]),
    "Ї": (3.6, [[(1.8, T), (1.8, B)], [(0.6, -1.6), (0.7, -1.6)], [(2.9, -1.6), (3.0, -1.6)]]),
    "К": (6.4, [[(1.4, T), (1.4, B)], [(1.4, 5.4), (5.4, T)], [(2.8, 4.4), (5.6, B)]]),
    "Л": (6.6, [[(0.7, B), (1.6, 6.0), (2.2, T), (5.2, T), (5.2, B)]]),
    "М": (8.2, [[(1.3, B), (1.4, T), (4.1, 6.2), (6.8, T), (6.9, B)]]),
    "Н": (6.6, [[(1.4, T), (1.4, B)], [(5.2, T), (5.2, B)], [(1.4, M), (5.2, M)]]),
    "О": (7.0, [[(2.5, T), (4.5, T), (5.6, 2.6), (5.6, 7.4), (4.5, B), (2.5, B), (1.4, 7.4), (1.4, 2.6), (2.5, T)]]),
    "П": (6.6, [[(1.4, B), (1.4, T), (5.2, T), (5.2, B)]]),
    "Р": (6.6, [[(1.4, B), (1.4, T), (4.2, T), (5.6, 2.6), (5.6, 4.6), (4.2, 6.0), (1.4, 6.0)]]),
    "С": (6.2, [[(5.3, 2.4), (4.3, T), (2.5, T), (1.4, 2.6), (1.4, 7.4), (2.5, B), (4.3, B), (5.3, 7.6)]]),
    "Т": (6.2, [[(0.5, T), (5.7, T)], [(3.1, T), (3.1, B)]]),
    "У": (6.6, [[(0.9, T), (3.4, 6.2)], [(5.7, T), (2.4, B), (1.0, B)]]),
    "Ф": (9.0, [[(4.5, -0.2), (4.5, 10.2)], [(2.6, 2.2), (1.0, 3.2), (1.0, 6.2), (2.6, 7.2), (6.4, 7.2),
                                                (8.0, 6.2), (8.0, 3.2), (6.4, 2.2), (2.6, 2.2)]]),
    "Х": (6.6, [[(0.9, T), (5.7, B)], [(5.7, T), (0.9, B)]]),
    "Ц": (7.2, [[(1.4, T), (1.4, B), (6.4, B), (6.4, 10.3)], [(5.2, T), (5.2, B)]]),
    "Ч": (6.4, [[(1.4, T), (1.4, 4.4), (2.4, 5.7), (5.0, 5.7)], [(5.0, T), (5.0, B)]]),
    "Ш": (9.0, [[(1.4, T), (1.4, B), (7.6, B), (7.6, T)], [(4.5, T), (4.5, B)]]),
    "Щ": (9.8, [[(1.4, T), (1.4, B), (8.6, B), (8.6, 10.3)], [(4.4, T), (4.4, B)], [(7.4, T), (7.4, B)]]),
    "Ь": (6.6, [[(1.4, T), (1.4, B), (4.3, B), (5.6, 7.5), (5.6, 5.6), (4.3, 4.4), (1.4, 4.4)]]),
    "Ю": (9.2, [[(1.4, T), (1.4, B)], [(1.4, M), (3.2, M)], [(4.4, T), (6.6, T), (7.8, 2.6), (7.8, 7.4), (6.6, B),
                                                            (4.4, B), (3.2, 7.4), (3.2, 2.6), (4.4, T)]]),
    "Я": (6.8, [[(5.4, B), (5.4, T), (2.6, T), (1.2, 2.6), (1.2, 4.6), (2.6, 6.0), (5.4, 6.0)], [(3.2, 6.0), (0.9, B)]]),
    "S": (6.4, [[(5.2, 2.3), (4.2, T), (2.4, T), (1.4, 2.4), (1.4, 3.8), (2.4, M), (4.2, M), (5.4, 6.2), (5.4, 7.6),
                 (4.4, B), (2.2, B), (1.0, 7.7)]]),
    "T": (6.2, [[(0.5, T), (5.7, T)], [(3.1, T), (3.1, B)]]),
    "A": (7.6, [[(0.5, B), (3.0, T), (4.6, T), (7.1, B)], [(1.8, 7.0), (5.8, 7.0)]]),
    "R": (6.8, [[(1.4, B), (1.4, T), (4.2, T), (5.6, 2.6), (5.6, 4.6), (4.2, 6.0), (1.4, 6.0)], [(3.4, 6.0), (5.9, B)]]),
    "!": (3.2, [[(1.6, T - 0.3), (1.6, 4.6)], [(1.6, 8.6)]]),
    "-": (4.6, [[(0.9, M), (3.7, M)]]),
    ".": (2.8, [[(1.4, 8.6)]]),
    ":": (2.8, [[(1.4, 4.4)], [(1.4, 8.6)]]),
    ",": (2.8, [[(1.6, 8.4), (1.0, 10.2)]]),
    " ": (2.6, []),
}

XT = 4.6  # small letters: centre line of their top (the x-height); baseline B as for capitals
SMALL: dict[str, tuple[float, list]] = {
    "а": (5.8, [[(1.6, XT), (4.0, XT), (4.6, 5.3), (4.6, B)], [(4.6, 6.6), (2.2, 6.6), (1.2, 7.4), (1.6, B), (4.6, B)]]),
    "б": (6.0, [[(4.8, T), (1.4, T), (1.4, B), (4.3, B), (4.9, 7.8), (4.9, 6.1), (4.3, 5.5), (1.4, 5.5)]]),
    "в": (5.8, [[(1.4, XT), (1.4, B), (4.2, B), (4.8, 7.9), (4.8, 7.1), (4.2, 6.6), (1.4, 6.6)],
                [(1.4, XT), (3.8, XT), (4.4, 5.1), (4.4, 6.1), (3.8, 6.6)]]),
    "г": (4.8, [[(1.4, B), (1.4, XT), (4.4, XT)]]),
    "ґ": (4.8, [[(1.4, B), (1.4, XT), (4.2, XT), (4.2, 2.6)]]),
    "д": (6.4, [[(0.8, 10.4), (0.8, B), (5.6, B), (5.6, 10.4)], [(4.6, B), (4.6, XT), (2.2, XT), (1.6, B)]]),
    "е": (5.8, [[(1.4, 6.6), (4.6, 6.6), (4.6, 5.2), (3.9, XT), (2.1, XT), (1.4, 5.2), (1.4, 7.9), (2.1, B), (4.6, B)]]),
    "є": (5.8, [[(4.6, 5.0), (3.9, XT), (2.1, XT), (1.4, 5.2), (1.4, 7.9), (2.1, B), (4.6, B)], [(1.4, 6.6), (3.8, 6.6)]]),
    "ж": (7.8, [[(3.9, XT), (3.9, B)], [(0.8, XT), (2.6, 6.4), (5.2, 6.4), (7.0, XT)], [(2.6, 6.4), (0.8, B)],
                [(5.2, 6.4), (7.0, B)]]),
    "з": (5.6, [[(1.0, 5.0), (1.8, XT), (3.8, XT), (4.6, 5.1), (4.4, 6.2), (3.6, 6.6), (2.4, 6.6)],
                [(3.6, 6.6), (4.7, 7.2), (4.7, 8.0), (3.8, B), (1.8, B), (1.0, 7.9)]]),
    "и": (6.2, [[(1.4, XT), (1.4, B), (4.8, XT), (4.8, B)]]),
    "й": (6.2, [[(1.4, XT), (1.4, B), (4.8, XT), (4.8, B)], [(2.0, 2.0), (2.6, 3.0), (3.6, 3.0), (4.2, 2.0)]]),
    "і": (2.8, [[(1.4, XT), (1.4, B)], [(1.4, 2.3)]]),
    "ї": (3.8, [[(1.9, XT), (1.9, B)], [(0.6, 2.3)], [(3.2, 2.3)]]),
    "к": (5.8, [[(1.4, XT), (1.4, B)], [(1.4, 6.7), (4.6, XT)], [(2.6, 6.2), (4.9, B)]]),
    "л": (6.0, [[(0.7, B), (1.8, 5.4), (2.2, XT), (4.6, XT), (4.6, B)]]),
    "м": (7.4, [[(1.3, B), (1.4, XT), (3.7, 7.2), (6.0, XT), (6.1, B)]]),
    "н": (6.0, [[(1.4, XT), (1.4, B)], [(4.6, XT), (4.6, B)], [(1.4, 6.6), (4.6, 6.6)]]),
    "о": (6.0, [[(2.2, XT), (3.8, XT), (4.8, 5.3), (4.8, 7.8), (3.8, B), (2.2, B), (1.2, 7.8), (1.2, 5.3), (2.2, XT)]]),
    "п": (6.0, [[(1.4, B), (1.4, XT), (4.6, XT), (4.6, B)]]),
    "р": (6.0, [[(1.4, 10.8), (1.4, XT), (3.8, XT), (4.8, 5.3), (4.8, 7.6), (3.8, B), (1.4, B)]]),
    "с": (5.6, [[(4.6, 5.0), (3.9, XT), (2.1, XT), (1.4, 5.2), (1.4, 7.9), (2.1, B), (4.6, B)]]),
    "т": (5.6, [[(0.5, XT), (5.1, XT)], [(2.8, XT), (2.8, B)]]),
    "у": (5.8, [[(1.0, XT), (2.9, 7.6)], [(4.8, XT), (2.0, 10.8), (0.9, 10.8)]]),
    "ф": (7.6, [[(3.8, T), (3.8, 10.8)], [(2.4, XT), (1.0, 5.4), (1.0, 7.6), (2.4, B), (5.2, B), (6.6, 7.6),
                                         (6.6, 5.4), (5.2, XT), (2.4, XT)]]),
    "х": (5.8, [[(0.9, XT), (4.9, B)], [(4.9, XT), (0.9, B)]]),
    "ц": (6.4, [[(1.4, XT), (1.4, B), (5.4, B), (5.4, 10.4)], [(4.4, XT), (4.4, B)]]),
    "ч": (5.8, [[(1.4, XT), (1.4, 6.0), (2.2, 6.9), (4.4, 6.9)], [(4.4, XT), (4.4, B)]]),
    "ш": (8.0, [[(1.4, XT), (1.4, B), (6.6, B), (6.6, XT)], [(4.0, XT), (4.0, B)]]),
    "щ": (8.6, [[(1.4, XT), (1.4, B), (7.4, B), (7.4, 10.4)], [(3.9, XT), (3.9, B)], [(6.4, XT), (6.4, B)]]),
    "ь": (5.8, [[(1.4, XT), (1.4, B), (4.0, B), (4.8, 7.9), (4.8, 7.2), (4.0, 6.5), (1.4, 6.5)]]),
    "ю": (7.8, [[(1.4, XT), (1.4, B)], [(1.4, 6.6), (2.8, 6.6)], [(4.4, XT), (5.6, XT), (6.6, 5.3), (6.6, 7.8),
                                                                    (5.6, B), (4.4, B), (3.4, 7.8), (3.4, 5.3), (4.4, XT)]]),
    "я": (6.0, [[(4.6, B), (4.6, XT), (2.4, XT), (1.4, 5.0), (1.4, 5.8), (2.4, 6.7), (4.6, 6.7)], [(2.8, 6.7), (1.0, B)]]),
}


def _glyph(c: str, mixed: bool) -> tuple[float, list]:
    """A letter's skeleton: small letters from SMALL in mixed-case styles, capitals otherwise."""
    if mixed and c in SMALL:
        # drawn on a tight grid; set wider and taller, so their counters stay open under a
        # heavy stroke (the original's x-height is about three quarters of the cap height)
        adv, lines = SMALL[c]
        return adv * 1.14, [[(px * 1.14, B - (B - py) * 1.2 if py > T else py) for px, py in line] for line in lines]
    return CAPS[c.upper()]


# per style: stroke width, horizontal scale, extra space between letters (units). The banner
# capitals are tall and narrow - FIGHT! is twice as tall as it is wide per letter.
STYLES = {"paper": (1.75, 0.66, 1.0), "block": (1.95, 0.95, 0.8), "round": (2.1, 1.0, 0.7),
          "bouncy": (2.1, 1.0, 0.7), "chunky": (2.0, 0.95, 0.6)}
JITTER = {"paper": (5, 0.35), "block": (5, 0.35), "bouncy": (6, 0.5), "chunky": (6, 0.45)}  # tilt deg, bounce
MIXED = {"chunky", "bouncy"}  # styles with small letters
WIDE = set("ЖМШЩЮФ")  # letters with three uprights or a bowl beside a stem: narrowed less


def text_mask(text: str, style: str, cap: float, ss: int, seed: int = 7,
              slant: float = 0.0) -> tuple[np.ndarray, float, float]:
    """The word as a boolean mask, `cap` pixels cap height, drawn `ss` times larger.
    Returns the mask and the x / y of its baseline origin inside it (in mask pixels).
    `slant` leans the letters right (x shifts by slant * height above the baseline)."""
    if style == "pop":
        return _pop_mask(text, cap, ss)
    if style == "pixel":  # STRIKE!: pixel letters two screen pixels wide
        mask, ox, base = _pop_mask(text, cap / 2, 1)
        mask = np.repeat(np.repeat(mask, 2 * ss, axis=0), 2 * ss, axis=1)
        return mask, ox * 2 * ss, base * 2 * ss
    unit = cap * ss / 10.0
    stroke, xscale, tracking = STYLES[style]
    width = stroke * unit
    rnd = random.Random(seed)
    mixed = style in MIXED
    pad = int(4 * unit)

    def narrow(c: str) -> float:
        return min(1.0, xscale * 1.45) if c.upper() in WIDE else xscale

    total = sum(_glyph(c, mixed)[0] * narrow(c) + tracking for c in text) * unit + 2 * pad + abs(slant) * 12 * unit
    img = Image.new("L", (int(total), int(14 * unit) + 2 * pad))
    draw = ImageDraw.Draw(img)
    x = pad
    top = pad + 2.5 * unit
    base = top + 10 * unit
    for c in text:
        adv, strokes = _glyph(c, mixed)
        xs = narrow(c)
        tilt, bounce = JITTER.get(style, (0, 0))
        if strokes and tilt:
            angle = math.radians(rnd.uniform(-tilt, tilt))
            dy, scale = rnd.uniform(-bounce, bounce), rnd.uniform(0.96, 1.05)
        else:
            angle, dy, scale = 0.0, 0.0, 1.0
        cx, cy = adv / 2, M

        def place(p):
            px, py = (p[0] - cx) * scale * xs, (p[1] - cy) * scale
            rx = px * math.cos(angle) - py * math.sin(angle) + cx
            ry = px * math.sin(angle) + py * math.cos(angle) + cy + dy
            X, Y = x + (rx - cx + cx * xs) * unit, top + ry * unit
            return X + slant * (base - Y), Y

        for line in strokes:
            pts = [place(p) for p in line]
            # marks above the cap line (the breve of Й, the dots of Ї) are lighter
            w = width * 0.9 if all(py < 0 for _, py in line) else width
            if style in ("round", "bouncy"):
                _round(draw, pts, w)
            else:
                _square(draw, pts, w, rnd if style == "chunky" else None)
        x += (adv * xs + tracking) * unit
    mask = np.asarray(img) > 127
    return mask, pad, base


def _round(draw: ImageDraw.ImageDraw, pts: list, width: float) -> None:
    r = width / 2
    for (xa, ya), (xb, yb) in zip(pts, pts[1:] or pts):  # a single point: just the dot
        draw.line([(xa, ya), (xb, yb)], fill=255, width=int(round(width)))
    for px, py in pts:
        draw.ellipse([px - r, py - r, px + r, py + r], fill=255)


def _square(draw: ImageDraw.ImageDraw, pts: list, width: float, rnd: random.Random | None = None) -> None:
    """Thick polyline with square ends (extended by half the width) and bevelled joins. With
    `rnd`, cut by hand: the ends flare out and every corner is a little off."""
    r = width / 2

    def cut(pt):
        if rnd is None:
            return pt
        return pt[0] + rnd.uniform(-0.09, 0.09) * width, pt[1] + rnd.uniform(-0.09, 0.09) * width
    if len(pts) == 1:  # a dot: a square of the stroke's width
        (px, py), = pts
        draw.polygon([(px - r, py - r), (px + r, py - r), (px + r, py + r), (px - r, py + r)], fill=255)
        return
    segs = list(zip(pts, pts[1:]))
    closed = len(pts) > 2 and pts[0] == pts[-1]
    corners = []
    for i, ((xa, ya), (xb, yb)) in enumerate(segs):
        dx, dy = xb - xa, yb - ya
        ln = math.hypot(dx, dy) or 1.0
        ux, uy = dx / ln, dy / ln
        nx, ny = -uy, ux
        ext_a = 0 if (i > 0 or closed) else r
        ext_b = 0 if (i < len(segs) - 1 or closed) else r
        a = (xa - ux * ext_a, ya - uy * ext_a)
        b = (xb + ux * ext_b, yb + uy * ext_b)
        fa = 1.18 if (rnd and ext_a) else 1.0  # flared free ends
        fb = 1.18 if (rnd and ext_b) else 1.0
        quad = [(a[0] + nx * r * fa, a[1] + ny * r * fa), (b[0] + nx * r * fb, b[1] + ny * r * fb),
                (b[0] - nx * r * fb, b[1] - ny * r * fb), (a[0] - nx * r * fa, a[1] - ny * r * fa)]
        draw.polygon([cut(q) for q in quad], fill=255)
        corners.append(quad)
    for i in range(len(segs) - 1 + (1 if closed else 0)):
        q1, q2 = corners[i], corners[(i + 1) % len(segs)]
        vx, vy = segs[i][1]
        draw.polygon([q1[1], q2[0], (vx, vy)], fill=255)
        draw.polygon([q1[2], q2[3], (vx, vy)], fill=255)


# --- pop: the game's own font -----------------------------------------------------------------

_POP: dict | None = None


def _pop() -> dict:
    global _POP
    if _POP is None:
        font = bcfnt.parse(blz.decompress((romfs() / "Font/pop_240px.bcfnz").read_bytes()))
        glyphs = {}
        for code in font.cmap:
            rows = np.array(bcfnt.glyph_rows(font, code), np.float32) / 15
            glyphs[code] = (rows, *font.widths[font.cmap[code]])
        folder = ROOT / "src/glyphs/pop_240px"
        for key, m in json.loads((folder / "metrics.json").read_text()).items():
            rows = np.asarray(Image.open(folder / f"{key}.png").convert("L"), np.float32) / 255
            glyphs[int(key, 16)] = (rows, m["left"], m["glyph_width"], m["char_width"])
        for alias, source in json.loads((ROOT / "src/glyphs/aliases.json").read_text()).items():
            glyphs[ord(alias)] = glyphs[ord(source)]
        _POP = {"glyphs": glyphs, "baseline": font.sheets.baseline, "cell": bcfnt.cell_size(font)}
    return _POP


POP_CAP = 17.0  # pop_240px: cap height in font pixels (H spans rows 7-24)


def pop_alpha(text: str) -> tuple[np.ndarray, float, float]:
    """The text in pop_240px at its own size (alpha 0..1); baseline origin x, y."""
    pop = _pop()
    cw, ch = pop["cell"]
    width = sum(pop["glyphs"].get(ord(c), pop["glyphs"][ord(" ")])[3] for c in text) + cw
    out = np.zeros((ch, int(width)), np.float32)
    x = 4  # a margin: some glyphs start left of the pen (negative left bearing)
    out = np.pad(out, ((0, 0), (0, 8)))
    for c in text:
        rows, left, _, adv = pop["glyphs"].get(ord(c), pop["glyphs"][ord(" ")])
        region = out[:, x + left : x + left + rows.shape[1]]
        np.maximum(region, rows[:, : region.shape[1]], out=region)
        x += adv
    return out, 4.0, float(pop["baseline"])


def _pop_mask(text: str, cap: float, ss: int) -> tuple[np.ndarray, float, float]:
    alpha, ox, base = pop_alpha(text)
    k = cap * ss / POP_CAP
    img = Image.fromarray((alpha * 255).astype(np.uint8), "L")
    big = img.resize((max(1, int(img.width * k)), max(1, int(img.height * k))), Image.Resampling.BICUBIC)
    return np.asarray(big) > 110, ox * k, base * k
