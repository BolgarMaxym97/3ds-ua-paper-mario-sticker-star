"""Draw the Ukrainian versions of the textures with English lettering.

    .venv/bin/python tools/textures.py [name ...]   # writes src/textures/<source>/<texture>.png
                                                     # and work/screens/09-textures/<texture>.png

Sources: the language packs (Lang/EUR_en.bin, decoded per texture) and the CGFX files that
come in an English variant (Effect/main/EUR_en.bctez). A texture is redrawn from its
English original by a list of elements, each replacing one word or line in a box:

    Word    a free-standing banner word (FIGHT!, GOAL!, Coins): the box is cleared and the
            new word is set in a heavy font with the original's rim and drop shadow; every
            pixel takes the colour the original has at the same depth from the edge of the
            word and the same height in its body (the method of the ALBW banners). With
            `paper`, the word sits on an opaque strip (the character name cards): only the
            pixels that differ from the strip are the word, and the strip is restored.
    Label   text on an opaque button or bubble: the box is repainted from the background
            (a text-free strip of the same button, or the pixels left and right of the box,
            row by row) and the new text is drawn flat, with an optional outline.

Everything is drawn SS times larger and scaled down once, so edges are antialiased like the
originals. The PNGs are committed; the build encodes them into the game's formats. Fonts
(OFL, src/textures/fonts): Oswald and Rubik for banners, Balsamiq Sans for the hand-drawn UI
lettering, Comfortaa for the thin minigame line. Needs numpy and scipy (requirements-dev.txt).
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).parent))
import blz  # noqa: E402
import cgfx  # noqa: E402
import langpack  # noqa: E402
import stickerfont  # noqa: E402
from extract import ROOT, romfs  # noqa: E402

FONT_DIR = ROOT / "src/textures/fonts"
STYLED = ("paper", "block", "round", "bouncy", "chunky", "pop", "pixel")  # stickerfont styles
OUT = ROOT / "src/textures"
PREVIEW = ROOT / "work/screens/09-textures"
SS = 4
DEPTH_BINS = 2
FILL_FROM = 5.0
ROW_BINS = 32
ROW_RANGE = (-0.75, 1.75)
Box = tuple[int, int, int, int]  # x0, y0, x1, y1


@dataclass
class Word:
    box: Box                    # the English word, cleared and sampled for colours
    text: str
    font: str = "paper"
    outline: float = 3.0        # rim around the letters, pixels
    shadow: float = 2.0         # drop shadow below the rim
    bold: float = 0.0           # letters thickened by this much
    room: Box | None = None     # where the new word may spread (default: the box)
    align: str = "center"       # within the room: center / left / right
    paper: bool = False         # on an opaque strip: restore it, sample only the lettering
    plain: tuple | None = None  # flat colour, no rim (a thin white line of text)
    slant: float = 0.0          # letters leaning right (HIT IT or SNIFIT!)
    match: bool = False         # strokes as thick as the original's (measured), not the style's


@dataclass
class Label:
    box: Box                    # the English text, repainted from the background
    text: str
    fill: tuple = (0, 0, 0)
    stroke: tuple | None = None
    width: float = 0.0          # stroke width, pixels
    font: str = "pop"
    size: int | None = None     # font px (default: fit the box height)
    src: tuple[int, int] | None = None  # text-free columns of the same button to tile from
    room: Box | None = None
    align: str = "center"
    icon: Box | None = None     # a picture (the HOME icon) placed where "{i}" stands
    bold: float = 0.0           # letters thickened by this much (the pop font is thin)
    fill2: tuple | None = None  # bottom colour of a top-to-bottom gradient fill
    outer: tuple | None = None  # a second rim outside the stroke (the white edge of a sticker)
    outer_width: float = 0.0
    slant: float = 0.0
    stretch: tuple[int, int, int] | None = None  # (plain column, right edge, most px): with a
                                # fixed size, a button made longer instead - its right end moves
                                # right as far as the text needs and the gap repeats the column


@dataclass
class Texture:
    source: str                 # "Lang" or a CGFX file of the romfs
    elements: list = field(default_factory=list)
    centre: bool = False        # keep the picture's middle where the original's was: a
                                # badge made longer to the right moves back left by half


def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    font = ImageFont.truetype(str(FONT_DIR / name), size)
    try:
        axes = font.get_variation_axes()
    except OSError:
        return font
    font.set_variation_by_axes([a["maximum"] if i == 0 else a["default"] for i, a in enumerate(axes)])
    return font


# --- Word: palette transfer ------------------------------------------------------------------

def _body(mask: np.ndarray) -> tuple[float, float]:
    rows = mask.sum(axis=1)
    covered = np.nonzero(rows >= rows.max() * 0.35)[0]
    return float(covered[0]), float(covered[-1] + 1)


def _row_bin(y: np.ndarray, body: tuple[float, float]) -> np.ndarray:
    """Height in the word's body to a palette row. Parts above or below the body (the stem of
    Ф, the tails of Ц and Д, a breve) take the colours of its top or bottom: Cyrillic has
    them where the English word had nothing to sample."""
    top, bottom = body
    rel = np.clip((y - top) / max(1.0, bottom - top), 0.02, 0.98)
    lo, hi = ROW_RANGE
    return np.clip(((rel - lo) / (hi - lo) * ROW_BINS).astype(int), 0, ROW_BINS - 1)


def _depth_bin(depth: np.ndarray) -> np.ndarray:
    return np.clip((depth * DEPTH_BINS).astype(int), 0, int(FILL_FROM * DEPTH_BINS))


def _palette(rgba: np.ndarray, mask: np.ndarray):
    depth = ndimage.distance_transform_edt(mask) - 0.5
    body = _body(mask)
    ys, xs = np.nonzero(mask)
    keys = _depth_bin(depth[ys, xs]) * ROW_BINS + _row_bin(ys + 0.5, body)
    colours = rgba[ys, xs]
    lum = colours[:, 0] * 3 + colours[:, 1] * 6 + colours[:, 2]
    bins = int(FILL_FROM * DEPTH_BINS) + 1
    table = np.zeros((bins, ROW_BINS, 4), np.float32)
    known = np.zeros((bins, ROW_BINS), bool)
    for key in np.unique(keys):
        sel = keys == key
        order = np.argsort(lum[sel])
        table[key // ROW_BINS, key % ROW_BINS] = colours[sel][order[len(order) // 2]]
        known[key // ROW_BINS, key % ROW_BINS] = True
    _, (iy, ix) = ndimage.distance_transform_edt(~known, sampling=(1.0, 0.25), return_indices=True)
    table = table[iy, ix]
    # one sampled row can catch a stray rim pixel and paint a line across every letter: the
    # colours change smoothly with the height
    table[..., :3] = ndimage.gaussian_filter1d(table[..., :3], 1.3, axis=1, mode="nearest")
    return table, body


def _alone(text: str, font: str, size: float, bold: float, slant: float = 0.0) -> tuple[np.ndarray, float]:
    """The text on its own canvas, SS-scaled, and the row of its baseline. `size` is the cap
    height in pixels for the game's styles (paper, round, pop), the font size for a TTF."""
    if font in STYLED:
        mask, _, base = stickerfont.text_mask(text, font, size, SS, slant=slant)
    else:
        f = _font(font, int(size * SS))
        l, t, r, b = f.getbbox(text, anchor="ls")
        pad = 4 * SS
        img = Image.new("L", (r - l + 2 * pad, b - t + 2 * pad))
        ImageDraw.Draw(img).text((pad - l, pad - t), text, font=f, fill=255, anchor="ls")
        mask, base = np.asarray(img) > 127, pad - t
    if bold > 0:
        mask = ndimage.distance_transform_edt(~mask) <= bold * SS
    elif bold < 0:  # thinner: eroded
        mask = ndimage.distance_transform_edt(mask) > -bold * SS
    pad = int((max(bold, 0) + 8) * SS)
    mask = np.pad(mask, pad)
    return mask, base + pad


def _place(mask: np.ndarray, x: float, y: float, size: tuple[int, int]) -> np.ndarray:
    """`mask` pasted with its (0, 0) at SS-pixel (x, y) of a w x h (1x) canvas."""
    w, h = size
    out = np.zeros((h * SS, w * SS), bool)
    x, y = int(round(x)), int(round(y))
    sy0, sx0 = max(0, -y), max(0, -x)
    dy0, dx0 = max(0, y), max(0, x)
    hh = min(mask.shape[0] - sy0, out.shape[0] - dy0)
    ww = min(mask.shape[1] - sx0, out.shape[1] - dx0)
    if hh > 0 and ww > 0:
        out[dy0:dy0 + hh, dx0:dx0 + ww] = mask[sy0:sy0 + hh, sx0:sx0 + ww]
    return out


def _shapes(word: Word, letters: np.ndarray, inner: float = 1.0) -> tuple[np.ndarray, np.ndarray]:
    """Depth and whole shape. `inner` stretches the depth inside a letter so that its
    middle lands where the original's does: thinner strokes than the original's would
    otherwise be all bevel and no fill."""
    out_dist = ndimage.distance_transform_edt(~letters) / SS
    in_dist = ndimage.distance_transform_edt(letters) / SS * inner
    if word.font in ("paper", "block"):  # the cut-paper rim has corners, not curves
        out_dist = np.minimum(out_dist * 1.0, ndimage.distance_transform_cdt(~letters, "chessboard") / SS * 1.08)
    rim = out_dist <= word.outline
    shift = int(round(word.shadow * SS))
    shadow = np.zeros_like(rim)
    if shift:
        shadow[shift:] = rim[:-shift]
    shape = rim | shadow
    # counters too small to show the background inside the rim are filled, not left as specks
    holes, n = ndimage.label(ndimage.binary_fill_holes(shape) & ~shape)
    if n:
        sizes = ndimage.sum(np.ones_like(holes), holes, range(1, n + 1))
        small = np.isin(holes, 1 + np.nonzero(sizes < (word.outline * SS * 2.5) ** 2)[0])
        shape |= small
    whole = ndimage.distance_transform_edt(shape) / SS
    depth = np.where(letters, word.outline + in_dist, np.minimum(whole, word.outline - out_dist))
    return np.where(shape, np.maximum(depth, 0.0), 0.0), shape


def _downsample(rgba: np.ndarray) -> np.ndarray:
    h, w = rgba.shape[0] // SS, rgba.shape[1] // SS
    a = rgba[..., 3:4] / 255.0
    pre = np.concatenate([rgba[..., :3] * a, a * 255.0], axis=-1)
    pre = pre.reshape(h, SS, w, SS, 4).mean(axis=(1, 3))
    alpha = pre[..., 3:4]
    rgb = np.where(alpha > 0, pre[..., :3] / np.maximum(alpha / 255.0, 1e-6), 0)
    return np.concatenate([rgb, alpha], axis=-1)


def _small(mask: np.ndarray) -> np.ndarray:
    h, w = mask.shape[0] // SS, mask.shape[1] // SS
    return mask.reshape(h, SS, w, SS).mean(axis=(1, 3)) > 0.5


def _extent(word: Word, size: float, bold: float):
    """The word alone: letters, whole shape (SS-scaled), baseline row; 1x width, height, body."""
    letters, base = _alone(word.text, word.font, size, bold, word.slant)
    shape = letters if word.plain else _shapes(word, letters)[1]
    small = _small(shape[: shape.shape[0] // SS * SS, : shape.shape[1] // SS * SS])
    ys, xs = np.nonzero(small)
    top, bottom = _body(small)
    return letters, shape, base, int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1), bottom - top


def _word_mask(word: Word, rgba: np.ndarray) -> np.ndarray:
    x0, y0, x1, y1 = word.box
    region = rgba[y0:y1, x0:x1]
    mask = region[..., 3] > 127
    if word.paper:
        paper = np.median(region[mask][:, :3], axis=0)
        mask &= np.abs(region[..., :3] - paper).sum(axis=-1) > 60
    full = np.zeros(rgba.shape[:2], bool)
    full[y0:y1, x0:x1] = mask
    return full


def render_word(word: Word, img: np.ndarray) -> None:
    h, w = img.shape[:2]
    mask = _word_mask(word, img)
    ys, xs = np.nonzero(mask)
    bx0, by0, bx1, by1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
    table, body = _palette(img, mask) if not word.plain else (None, _body(mask))
    x0, y0, x1, y1 = word.box
    if word.paper:
        region = img[y0:y1, x0:x1]
        paper = np.median(region[region[..., 3] > 127][:, :3], axis=0)
        sel = mask[y0:y1, x0:x1]
        grown = ndimage.binary_dilation(sel, iterations=2) & (region[..., 3] > 127)
        region[grown, :3] = paper
    else:
        img[y0:y1, x0:x1] = 0
    rx0, ry0, rx1, ry1 = word.room or word.box
    rx0, rx1 = max(rx0, 1), min(rx1, w - 1)  # filtering must not pull in the opposite edge
    body_h = body[1] - body[0]
    orig_in = ndimage.distance_transform_edt(mask)
    orig_half = max(np.percentile(orig_in[mask], 80) - (0 if word.plain else word.outline), 0.8)
    bold = word.bold
    for _ in range(3 if word.match and word.font in STYLED else 1):
        found = None
        lo, hi = 3.0, (ry1 - ry0) * (1.25 if word.font in STYLED else 2.0)
        for _ in range(14):  # the biggest size that fits: width, height and the original's body
            size = (lo + hi) / 2
            letters, shape, base0, ew, eh, bh = _extent(word, size, bold)
            if ew <= rx1 - rx0 and eh <= ry1 - ry0 and bh <= body_h + 0.5:
                found, lo = (letters, shape, base0), size
            else:
                hi = size
        if found is None:
            break
        new_half = np.percentile(ndimage.distance_transform_edt(found[0])[found[0]], 80) / SS
        if abs(new_half - orig_half) < 0.35:
            break
        bold += (orig_half - new_half) * 0.9  # as thick as the original's strokes
    letters, shape, base0 = found
    sys_, sxs = np.nonzero(shape)
    sx0, sx1 = sxs.min() / SS, (sxs.max() + 1) / SS
    sw = sx1 - sx0
    if word.align == "left":
        x = max(rx0, bx0)
    elif word.align == "right":
        x = min(rx1, bx1) - sw
    else:
        x = (bx0 + bx1) / 2 - sw / 2
    x = min(max(x, rx0), rx1 - sw)
    edge = 0 if word.plain else word.shadow
    base = body[1] - edge
    sy0, sy1 = sys_.min() / SS, (sys_.max() + 1) / SS
    base = min(base, ry1 - (sy1 - base0 / SS))
    base = max(base, ry0 + (base0 / SS - sy0))
    letters = _place(letters, (x - sx0) * SS, base * SS - base0, (w, h))
    if word.plain:
        rgba = np.zeros(letters.shape + (4,), np.float32)
        rgba[letters] = (*word.plain, 255)
    else:
        orig_half = np.percentile(orig_in[mask], 90) - word.outline
        new_half = np.percentile(ndimage.distance_transform_edt(letters)[letters], 90) / SS
        inner = max(1.0, orig_half / max(new_half, 0.5))
        depth, shape = _shapes(word, letters, inner)
        new_body = _body(_small(shape))
        rows = _row_bin((np.arange(h * SS) + 0.5) / SS, new_body)[:, None]
        rgba = table[_depth_bin(depth), rows].copy()
        rgba[..., 3] = np.where(shape, rgba[..., 3], 0)
    _over(img, _downsample(rgba))


def _over(img: np.ndarray, top: np.ndarray) -> None:
    a = top[..., 3:4] / 255.0
    b = img[..., 3:4] / 255.0
    out_a = a + b * (1 - a)
    rgb = np.where(out_a > 0, (top[..., :3] * a + img[..., :3] * b * (1 - a)) / np.maximum(out_a, 1e-6), 0)
    img[...] = np.concatenate([rgb, out_a * 255.0], axis=-1)


# --- Label: repaint and draw ------------------------------------------------------------------

def _repaint(label: Label, img: np.ndarray) -> None:
    """Remove the English text. The pixels that stand out from the row's usual colour (the
    letters and their outline) are filled from the background around them, by repeated
    averaging - smooth, but it keeps the button's own shading and the edges of the box."""
    x0, y0, x1, y1 = label.box
    frame = np.concatenate([img[y0:y1, x0, 3], img[y0:y1, x1 - 1, 3], img[y0, x0:x1, 3], img[y1 - 1, x0:x1, 3]])
    if np.median(frame) < 60:  # on a transparent sheet: just clear the box
        img[y0:y1, x0:x1] = 0
        return
    if not label.src and img[y0:y1, x0:x1, 3].min() > 200:
        region = img[y0:y1, x0:x1]
        ref = np.median(region, axis=1, keepdims=True)
        text = np.abs(region[..., :3] - ref[..., :3]).sum(axis=-1) > 70
        text = ndimage.binary_dilation(text, iterations=2)
        known = ~text
        fill = region.copy()
        fill[text] = 0
        weight = known.astype(np.float32)
        for _ in range(60):
            num = ndimage.uniform_filter(fill * weight[..., None], size=(3, 3, 1))
            den = ndimage.uniform_filter(weight, size=3)
            est = num / np.maximum(den[..., None], 1e-6)
            fill = np.where(text[..., None], est, region)
            weight = np.where(text, np.minimum(1.0, den * 1.5), 1.0)
        region[...] = fill
        return
    if label.src:
        s0, s1 = label.src
        strip = img[y0:y1, s0:s1].copy()
        for x in range(x0, x1):
            img[y0:y1, x] = strip[:, (x - x0) % (s1 - s0)]
        return
    left = img[y0:y1, max(x0 - 1, 0)]
    right = img[y0:y1, min(x1, img.shape[1] - 1)]
    for i, x in enumerate(range(x0, x1)):
        k = (i + 0.5) / (x1 - x0)
        img[y0:y1, x] = left * (1 - k) + right * k


def _label_line(label: Label, part: str, cap: float, icon) -> tuple[np.ndarray, float]:
    """One line of a label as a mask (SS-scaled) and its baseline row; icons as -1 cells."""
    chunks = part.split("{i}")
    masks, bases = [], []
    for n, chunk in enumerate(chunks):
        if chunk:
            m, b = _alone(chunk, label.font, cap, label.bold, label.slant)
            cols = np.nonzero(m.any(axis=0))[0]
            m = m[:, max(cols[0] - SS, 0): cols[-1] + 1 + SS] if len(cols) else m[:, :1]
            if chunk.startswith(" ") or chunk.endswith(" "):
                space = int(cap * 0.3 * SS)
                m = np.pad(m, ((0, 0), (space if chunk.startswith(" ") else 0, space if chunk.endswith(" ") else 0)))
            masks.append(m.astype(np.int8))
            bases.append(b)
        if n < len(chunks) - 1:
            ih, iw = icon.shape[:2]
            m = -np.ones((ih * SS, (iw + 2) * SS), np.int8)
            masks.append(m)
            bases.append(None)
    base = max(b for b in bases if b is not None)
    height = max(m.shape[0] + (base - b if b is not None else 0) for m, b in zip(masks, bases)) + int(cap * SS)
    width = sum(m.shape[1] for m in masks)
    out = np.zeros((int(height), int(width)), np.int8)
    x = 0
    for m, b in zip(masks, bases):
        y = int(base - b) if b is not None else int(base - cap * 0.5 * SS - m.shape[0] / 2)
        out[y:y + m.shape[0], x:x + m.shape[1]] = np.where(m != 0, m, out[y:y + m.shape[0], x:x + m.shape[1]])
        x += m.shape[1]
    return out, base


def _measure(label: Label, parts: list[str], cap: float, icon) -> tuple[list, float, float]:
    lines = [_label_line(label, part, cap, icon) for part in parts]
    widths = [np.nonzero((m != 0).any(axis=0))[0] for m, _ in lines]
    width = max(c[-1] - c[0] + 1 for c in widths) / SS + 2 * label.width
    return lines, width, cap * 1.55 * len(parts) + 2 * label.width


def render_label(label: Label, img: np.ndarray, original: np.ndarray) -> None:
    h, w = img.shape[:2]
    _repaint(label, img)
    rx0, ry0, rx1, ry1 = label.room or label.box
    parts = label.text.split("\n")
    icon = None
    if label.icon:
        ix0, iy0, ix1, iy1 = label.icon
        icon = original[iy0:iy1, ix0:ix1].copy()
    if label.stretch and label.size:
        # a longer button rather than smaller letters, as far as the texture allows
        col, edge, most = label.stretch
        _, width, _ = _measure(label, parts, label.size, icon)
        extra = int(min(max(0, np.ceil(width - (rx1 - rx0))), most))
        if extra:
            img[:, edge + extra:] = img[:, edge:w - extra].copy()
            img[:, col:edge + extra] = img[:, col:col + 1]
            rx1 += extra
    best = None
    lo, hi = 3.0, label.size or (ry1 - ry0) / len(parts) * 0.95
    lines, width, height = _measure(label, parts, hi, icon)
    if width <= rx1 - rx0 and height <= ry1 - ry0 + hi * 0.5:
        best = (hi, lines)
    else:
        for _ in range(12):
            cap = (lo + hi) / 2
            lines, width, height = _measure(label, parts, cap, icon)
            if width <= rx1 - rx0 and height <= ry1 - ry0 + cap * 0.5:
                best, lo = (cap, lines), cap
            else:
                hi = cap
    if best is None:
        raise SystemExit(f"{label.text!r} does not fit {label.room or label.box}")
    cap, lines = best
    step = cap * 1.55 * SS
    first = ((ry0 + ry1) / 2) * SS - step * len(lines) / 2 + step * 0.5 + cap * 0.5 * SS
    text = np.zeros((h * SS, w * SS), bool)
    icons = np.zeros((h * SS, w * SS), bool)
    for n, (m, base) in enumerate(lines):
        cols = np.nonzero((m != 0).any(axis=0))[0]
        m = m[:, cols[0]:cols[-1] + 1]
        lw = m.shape[1]
        if label.align == "left":
            x = (rx0 + label.width + 1) * SS
        elif label.align == "right":
            x = (rx1 - label.width - 1) * SS - lw
        else:
            x = (rx0 + rx1) / 2 * SS - lw / 2
        y = first + n * step - base
        text |= _place(m > 0, x, y, (w, h))
        placed = _place(m < 0, x, y, (w, h))
        if placed.any():
            icons |= placed
    rgba = np.zeros((h * SS, w * SS, 4), np.float32)
    dist = ndimage.distance_transform_edt(~text) if (label.width or label.outer_width) else None
    if label.outer and label.outer_width:
        rgba[dist <= (label.width + label.outer_width) * SS] = (*label.outer, 255)
    if label.width and label.stroke:
        rgba[dist <= label.width * SS] = (*label.stroke, 255)
    if label.fill2:
        ys = np.nonzero(text.any(axis=1))[0]
        k = np.clip((np.arange(h * SS) - ys.min()) / max(1, ys.max() - ys.min()), 0, 1)[:, None, None]
        grad = np.array(label.fill, np.float32) * (1 - k) + np.array(label.fill2, np.float32) * k
        colour = np.broadcast_to(grad, (h * SS, w * SS, 3))
        rgba[text, :3] = colour[text]
        rgba[text, 3] = 255
    else:
        rgba[text] = (*label.fill, 255)
    _over(img, _downsample(rgba))
    if icon is not None and icons.any():
        ys, xs = np.nonzero(_small(icons))
        iy, ix = ys.min(), xs.min()
        ih, iw = icon.shape[:2]
        _over(img[iy:iy + ih, ix:ix + iw], icon[: h - iy, : w - ix])


# --- textures ----------------------------------------------------------------------------------

W, D = (255, 255, 255), (0, 0, 0)
INK = (40, 30, 20)
EFFECT = "Effect/main/EUR_en.bctez"


def access(text: str) -> Texture:
    """The action badges: (A) and a verb on a grey bar from x 50 to 96; a longer verb makes
    the bar longer, up to the texture's edge."""
    return Texture(EFFECT, [Label((51, 7, 94, 24), text, INK, size=10.5, bold=0.35, align="left",
                                  room=(51, 8, 95, 24), stretch=(60, 94, 31))], centre=True)


def bubble(text: str) -> Texture:
    return Texture(EFFECT, [Label((26, 12, 102, 40), text, INK, size=16, bold=0.3, room=(26, 12, 102, 40))])


TEXTURES: dict[str, Texture] = {
    "lg_ad_gameover": Texture("Lang", [Word((0, 0, 256, 64), "КІНЕЦЬ ГРИ", "round", outline=2, shadow=1)]),
    "lg_ad_goal": Texture("Lang", [Word((0, 0, 256, 128), "ФІНІШ!")]),
    "lg_ad_home": Texture("Lang", [Label((56, 22, 200, 62), "Натисни {i}, щоб повернутися\nдо меню HOME.", W, bold=0.4,
                                         room=(4, 22, 252, 62), icon=(104, 26, 123, 44)),
                                   # the translator's credit in the empty band above the HOME hint
                                   Label((4, 6, 252, 18), "переклад: Bolhar Maksym", (110, 110, 110), size=9, bold=0.1)]),
    "lg_ad_press_start": Texture("Lang", [Word((0, 0, 256, 64), "Натисни START", "chunky", outline=2, shadow=1)]),
    "lg_ad_royalseal_get": Texture("Lang", [Word((0, 0, 512, 128), "Є Королівська наліпка!", "chunky")]),
    "lg_eff_billi_nice": Texture("Lang", [Word((0, 0, 256, 64), "ЧУДОВИЙ УДАР!", "Comfortaa.ttf", outline=0,
                                               shadow=0, plain=(255, 255, 255))]),
    "lg_eff_bowling_replay": Texture("Lang", [Word((0, 0, 128, 32), "ПОВТОР", "paper", outline=1.5, shadow=0)]),
    "lg_eff_bowling_strike": Texture("Lang", [Word((0, 0, 180, 32), "СТРАЙК!", "pixel", outline=0, shadow=0, room=(0, 0, 190, 32), match=False)]),
    "lg_eff_btl_block": Texture("Lang", [Word((0, 0, 256, 64), "БЛОК!", "chunky")]),
    "lg_eff_btl_fight": Texture("Lang", [Word((0, 0, 256, 128), "БИТВА!")]),
    "lg_eff_btl_nice": Texture("Lang", [Word((0, 0, 512, 128), "КЛАС!", "block")]),
    "lg_eff_btl_perfect": Texture("Lang", [Word((0, 0, 512, 64), "ІДЕАЛЬНИЙ", "block"), Word((0, 64, 512, 128), "БОНУС!", "block")]),
    "lg_eff_btl_playboll": Texture("Lang", [Word((0, 0, 512, 128), "ГРАЄМО!")]),
    "lg_eff_curling_winner": Texture("Lang", [Label((0, 0, 256, 64), "ПЕРЕМОЖЕЦЬ!", W, (24, 44, 110), 1.8, font="PTSerif-Bold.ttf", room=(2, 10, 254, 58))]),
    "lg_eff_ent_kamek": Texture("Lang", [Word((10, 4, 246, 60), "Камек", "chunky", outline=2.5, shadow=1.0, paper=True)]),
    "lg_eff_ent_kupa": Texture("Lang", [Word((10, 4, 246, 60), "Боузер", "chunky", outline=2.5, shadow=1.0, paper=True)]),
    "lg_eff_ent_kupajr": Texture("Lang", [Word((10, 4, 246, 60), "Боузер мл.", "chunky", outline=2.5, shadow=1.0, paper=True)]),
    "lg_eff_ent_lucy": Texture("Lang", [Word((10, 4, 246, 60), "Керсті", "chunky", outline=2.5, shadow=1.0, paper=True)]),
    "lg_eff_ent_mario": Texture("Lang", [Word((24, 4, 234, 60), "Маріо", "chunky", outline=2.5, shadow=1.0, paper=True)]),
    "lg_map_ed": Texture("Lang", [Word((0, 0, 256, 64), "Кінець", "chunky")]),
    "lg_map_festa": Texture("Lang", [Word((0, 0, 200, 60), "СВЯТО", "chunky", room=(0, 0, 256, 60)),
                                     Word((30, 66, 170, 128), "НАЛІПОК", "chunky", room=(0, 66, 256, 128))]),
    "lg_map_shop": Texture("Lang", [Word((100, 0, 412, 128), "КРАМНИЦЯ", "block", room=(0, 0, 512, 128))]),
    "lg_ui_bt_slot": Texture("Lang", [Word((0, 0, 256, 64), "БОЙОВЕ КОЛЕСО", "block")]),
    "lg_ui_bk_sousa": Texture("Lang", [Word((0, 0, 128, 32), "Керування", "chunky", outline=1.5, shadow=1)]),
    "lg_ui_qiz_answer": Texture("Lang", [Word((0, 0, 256, 64), "ПРАВИЛЬНО!", "round"),
                                         Word((0, 64, 256, 128), "НА ЖАЛЬ!", "round")]),
    "lg_ui_qiz_gameclear": Texture("Lang", [Word((0, 0, 256, 64), "ПРОЙДЕНО!", "round")]),
}


TEAL, GOLD, PINK = (22, 62, 70), (92, 60, 8), (110, 22, 40)


def praise(align: str) -> list:
    """EXCELLENT / GREAT / NICE, one line each, in their own colours."""
    rows = [(0, 0, 256, 44), (0, 44, 256, 86), (0, 86, 256, 128)]
    return [Word(box, text, "chunky", outline=2.5, shadow=1.5, align=align)
            for box, text in zip(rows, ("ЧУДОВО", "СУПЕР", "ДОБРЕ"))]


TEXTURES.update({
    "lg_eff_btl_praise": Texture("Lang", praise("right")),
    "lg_eff_btl_praise_mario": Texture("Lang", praise("left")),
    "lg_eff_btl_praise_robj": Texture("Lang", praise("right")),
    "lg_ui_bk_btn": Texture("Lang", [
        Label((40, 12, 100, 47), "Крути", W, D, 1.4, size=13, bold=0.5),
        Label((200, 14, 300, 48), "Готово!", W, D, 1.4, size=13, bold=0.5),
        Label((18, 58, 74, 84), "Назад", TEAL, size=11, bold=0.4, src=(200, 236)),
        Label((104, 58, 168, 84), "Тікати", GOLD, size=11, bold=0.4),
        # the game shows these two bars only up to about x 460 (the screen edge)
        Label((364, 9, 458, 28), "Закрити", W, size=9.5, bold=0.3, align="left", room=(364, 9, 458, 28)),
        Label((364, 30, 458, 48), "Альбом", W, size=9.5, bold=0.3, align="left", room=(364, 30, 458, 48)),
        Label((389, 63, 488, 83), "Сортувати наліпки", W, size=9.5, bold=0.3, align="left", room=(389, 63, 496, 83)),
        Label((2, 100, 68, 126), "Наліпки", W, D, 1.3, size=11, bold=0.5),
        Label((76, 100, 140, 126), "Шматки", W, D, 1.3, size=11, bold=0.5),
        Label((148, 100, 212, 126), "Штуки", W, D, 1.3, size=11, bold=0.5),
        Label((220, 100, 284, 126), "Стан", W, D, 1.3, size=11, bold=0.5),
    ]),
    "lg_ui_bk_status": Texture("Lang", [
        # sticker-style labels: fill, a thin dark line, a white edge outside it (colours of the original)
        Label((0, 0, 116, 43), "Маріо", (225, 45, 10), (38, 19, 11), 2.4, font="chunky", fill2=(255, 205, 30),
              outer=(235, 235, 235), outer_width=1.4, room=(4, 1, 114, 31)),  # ink must end by row 38, as Mario's: the HP label starts at row 40
        Label((20, 44, 58, 70), "ОЗ", (246, 122, 138), (89, 45, 55), 1.0, font="bouncy", fill2=(226, 96, 112),
              outer=(243, 243, 243), outer_width=1.6, align="left", size=13.5, room=(20, 44, 128, 70)),
        Label((20, 70, 80, 97), "Монети", (176, 232, 76), (46, 52, 40), 1.0, font="bouncy", fill2=(132, 202, 52),
              outer=(231, 231, 231), outer_width=1.6, align="left", size=13.5, room=(20, 70, 128, 97)),
        Label((20, 97, 76, 123), "Комета", (122, 226, 246), (41, 56, 59), 1.0, font="bouncy", fill2=(78, 190, 226),
              outer=(237, 237, 237), outer_width=1.6, align="left", size=13.5, room=(20, 97, 128, 123)),
        Label((20, 123, 68, 150), "Час", (166, 134, 242), (83, 69, 120), 1.0, font="bouncy", fill2=(122, 94, 214),
              outer=(245, 245, 245), outer_width=1.6, align="left", size=13.5, room=(20, 123, 128, 150)),
        # plain labels: cream letters, dark outline
        Label((0, 152, 128, 181), "Місцевість", (246, 244, 222), (39, 36, 7), 1.5, bold=0.8, size=13),
        # shown only up to x 96
        Label((0, 181, 128, 222), "Королівські\nналіпки", (246, 242, 242), (46, 31, 31), 1.5, bold=0.8, size=12,
              room=(0, 181, 92, 222)),
    ]),
    "lg_ui_bt_help": Texture("Lang", [
        Label((44, 44, 112, 63), "Деталі", INK, size=11, bold=0.4, align="left", room=(44, 44, 118, 63)),
        Label((52, 74, 98, 93), "Назад", INK, size=11, bold=0.4, align="left", room=(52, 74, 116, 93)),
        Label((68, 101, 122, 123), "Зберегти", INK, size=11, bold=0.4, room=(66, 101, 124, 123)),
    ]),
    "lg_ui_guide": Texture("Lang", [
        Label((53, 14, 109, 38), "Купити", PINK, size=10, bold=0.35, align="left"),
        Label((53, 53, 109, 77), "Вийти", TEAL, size=10, bold=0.35, align="left"),
        Label((53, 92, 109, 116), "Жбурнути", PINK, size=10, bold=0.35, align="left"),
        Label((150, 14, 234, 38), "Так", PINK, size=11, bold=0.4),
        Label((150, 53, 234, 77), "Ні", TEAL, size=11, bold=0.4),
        Label((180, 92, 236, 116), "Далі", PINK, size=10, bold=0.35, align="left"),
    ]),
    "lg_ui_sv_menu": Texture("Lang", [
        # the play time follows at a fixed place: no wider or taller than "Play Time" (x 11-63)
        Label((6, 82, 70, 101), "Час гри", W, size=10, bold=0.3, align="left", room=(9, 84, 64, 99)),
        Word((34, 100, 94, 127), "НОВА ГРА", "chunky", outline=1.4, shadow=0.8, room=(20, 100, 108, 127)),
        Word((34, 126, 94, 152), "НОВА ГРА", "chunky", outline=1.4, shadow=0.8, room=(20, 126, 108, 152)),
        Label((51, 160, 104, 180), "Назад", TEAL, size=11, bold=0.4, room=(51, 160, 106, 180)),
        Label((24, 194, 104, 215), "Видалити", GOLD, size=11, bold=0.4, room=(22, 194, 106, 215)),
        Label((24, 228, 104, 249), "Копіювати", GOLD, size=11, bold=0.4, room=(22, 228, 106, 249)),
    ]),
    "lg_ui_qiz_logo": Texture("Lang", [
        Word((40, 0, 216, 52), "БИЙ", "bouncy", outline=3, shadow=2, slant=0.22),
        Word((40, 52, 216, 69), "або", "bouncy", outline=1.5, shadow=1, slant=0.22),
        Word((40, 69, 216, 128), "СНІФІТ!", "bouncy", outline=3, shadow=2, slant=0.22),
    ]),
    "lg_ui_qiz_name": Texture("Lang", [
        Word((0, 0, 128, 26), "Учасник", "bouncy", outline=1.4, shadow=0.8),
        Word((0, 26, 128, 52), "Ведучий", "bouncy", outline=1.4, shadow=0.8),
        Word((0, 52, 128, 90), "Маріо", "bouncy", outline=2.0, shadow=1),
        Word((0, 90, 128, 128), "Сніфіт", "bouncy", outline=2.0, shadow=1),
    ]),
    "lg_ui_qiz_nokori": Texture("Lang", [Word((0, 0, 128, 40), "Лишилось:", "bouncy", outline=1.4, shadow=0.8)]),
})


for _key, _text in {"check": "Оглянути", "enter": "Увійти", "listen": "Слухати", "open": "Відчинити",
                    "peel": "Віддерти", "pull": "Тягнути", "read": "Читати", "stick": "Наліпити",
                    "talk": "Говорити"}.items():
    TEXTURES[f"access_{_key}"] = access(_text)
for _key, _text in {"bye": "Бувай!", "help": "Рятуй!", "wai": "Ура!", "yatta": "Так!"}.items():
    TEXTURES[f"fuki_{_key}"] = bubble(_text)


def originals() -> dict[str, tuple[str, bytes, cgfx.Texture]]:
    """Every texture by name: its source, the CGFX it lives in and its entry."""
    out = {}
    for entry in langpack.load(romfs() / "Lang", "en"):
        data = entry.cgfx()
        for t in cgfx.textures(data):
            out[t.name] = ("Lang", data, t)
    data = blz.decompress((romfs() / EFFECT).read_bytes())
    for t in cgfx.textures(data):
        out[t.name] = (EFFECT, data, t)
    return out


def main() -> None:
    only = set(sys.argv[1:])
    source = originals()
    PREVIEW.mkdir(parents=True, exist_ok=True)
    for name, tex in TEXTURES.items():
        if only and name not in only:
            continue
        where, data, entry = source[name]
        original = np.asarray(cgfx.read(data, entry).convert("RGBA"), np.float32)
        img = original.copy()
        for element in tex.elements:
            if isinstance(element, Word):
                render_word(element, img)
            else:
                render_label(element, img, original)
        if tex.centre:
            img = _recentre(img, original)
        out = Image.fromarray(np.clip(np.rint(img), 0, 255).astype(np.uint8), "RGBA")
        folder = OUT / where
        folder.mkdir(parents=True, exist_ok=True)
        out.save(folder / f"{name}.png")
        _preview(Image.fromarray(original.astype(np.uint8), "RGBA"), out, PREVIEW / f"{name}.png")
    _overview()
    print(f"{len(only) or len(TEXTURES)} textures")


def _overview() -> None:
    """All previews on one sheet: work/screens/09-textures/_all.png."""
    sheets = [Image.open(p) for p in sorted(PREVIEW.glob("*.png")) if not p.name.startswith("_")]
    for img in sheets:
        img.thumbnail((1040, 520))
    columns, gap = 2, 8
    col_w = max(i.width for i in sheets)
    rows = [sheets[i:i + columns] for i in range(0, len(sheets), columns)]
    height = sum(max(i.height for i in row) + gap for row in rows)
    out = Image.new("RGBA", (col_w * columns + gap, height), (20, 20, 28, 255))
    y = 0
    for row in rows:
        for n, img in enumerate(row):
            out.alpha_composite(img.convert("RGBA"), (n * (col_w + gap), y))
        y += max(i.height for i in row) + gap
    out.save(PREVIEW / "_all.png")


def _recentre(img: np.ndarray, original: np.ndarray) -> np.ndarray:
    def middle(a: np.ndarray) -> float:
        cols = np.nonzero((a[..., 3] > 20).any(axis=0))[0]
        return (cols[0] + cols[-1]) / 2
    shift = int(round(middle(img) - middle(original)))
    if shift <= 0:
        return img
    out = np.zeros_like(img)
    out[:, : img.shape[1] - shift] = img[:, shift:]
    return out


def _preview(original: Image.Image, new: Image.Image, path: Path) -> None:
    w, h = original.size
    sheet = Image.new("RGBA", (w * 2 + 8, h), (60, 60, 90, 255))
    sheet.alpha_composite(original, (0, 0))
    sheet.alpha_composite(new, (w + 8, 0))
    zoom = 2 if w <= 256 else 1
    sheet.resize((sheet.width * zoom, sheet.height * zoom), Image.Resampling.NEAREST).save(path)


if __name__ == "__main__":
    main()
