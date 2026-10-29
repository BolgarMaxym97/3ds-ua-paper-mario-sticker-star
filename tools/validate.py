"""Check the translation before building: tags, glyphs, line widths and line breaks.

    .venv/bin/python tools/validate.py [file ...]          # errors only, exit 1 if any
    .venv/bin/python tools/validate.py --report [file ...]  # + the 30 tightest lines

Sticker Star breaks its lines by hand (\\n) and its pages with {t:0.4:}; the game does not
re-wrap. So every line is measured in pixels with the dialog font (pop_120px, charWidth from
CWDH, the new letters from src/glyphs) and scaled by any {t:0.2:<percent u16>} Size tag in
force. The limit is the widest line the five EU languages have:

    dialogue files      the widest original line of the whole file - they share one window
    UI_FILES            the widest original among the labels of the same family (the label up
                        to its first "_": SL_*, WM_*, FILEM_*, SHOP_*) - a list of names, the file
                        menu, a shop's lines sit in a box of their own

A wider line is allowed only through src/limits.json: {"<file>:<label>": {"px": N, "seen":
screenshot}} once it was seen fitting on screen, or {"px": N, "why": reason} meanwhile - those
are listed at the end of every run until a screenshot confirms them. "<file>" alone widens
the shared box of a dialogue file.

Lines on a page may not exceed the most any original of that message has on any page.

Stand-ins, the same for the originals and the translation so they cancel out: an inserted
sticker / item name ({t:3.1}) is the widest sticker name, a number ({t:3.2}, printf format in
its arguments) as many zeros as the format pads to (3 for %d), a button icon ({t:2.2}) is
ICON px wide.

Errors: a tag missing, added or changed (the colour tag 0.3 only has to stay balanced),
an apostrophe other than ʼ, a Russian letter or word (ы э ъ ё, "нет"...), a character the font cannot draw, a line wider or a page longer
than any original, a line ending on a one-letter word ("у", "і", "з"...).
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import bcfnt  # noqa: E402
import blz  # noqa: E402
from extract import ROOT, romfs  # noqa: E402

LANGS = ("en", "fr", "de", "es", "it")
FONT = "pop_120px"
UI_FILES = {"global", "worldmap", "SealMuseum", "StaffCredit"}


def family(label: str) -> str:
    """SL_JUMP -> SL; credit labels without "_" (T02, N000) -> their letters (T, N)."""
    return label.split("_", 1)[0] if "_" in label else label.rstrip("0123456789")
TAG = re.compile(r"\{(/?)t:(\d+)\.(\d+)(?::([0-9a-fA-F]*))?\}")
PAGE = "{t:0.4:}"
APOSTROPHE = re.compile(r"[А-Яа-яІіЇїЄєҐґ]['’][А-Яа-яІіЇїЄєҐґ]")
# Russian letters and words that slip into Ukrainian text ("Не-е-ет" was seen on screen)
RUSSIAN = re.compile(r"[ыэъёЫЭЪЁ]|\b(?:нет|не(?:-?е)+-?т|что|это|если|ещё|тоже|когда|сейчас|почему|хорошо|только|очень|теперь|здесь)\b", re.I)
HANGING = set("аіїйвузоАІЇЙВУЗО")  # one-letter words that must not end a line
ICON = 15
FORMAT = re.compile(r"%0?(\d*)d")


class Font:
    def __init__(self) -> None:
        font = bcfnt.parse(blz.decompress((romfs() / f"Font/{FONT}.bcfnz").read_bytes()))
        self.widths = {code: font.widths[index][2] for code, index in font.cmap.items()}
        folder = ROOT / "src/glyphs"
        if (folder / FONT / "metrics.json").exists():
            for key, m in json.loads((folder / FONT / "metrics.json").read_text()).items():
                self.widths[int(key, 16)] = m["char_width"]
            for alias, source in json.loads((folder / "aliases.json").read_text()).items():
                self.widths[ord(alias)] = self.widths[ord(source)]
        for code in map(ord, "¤¦¯¸Þþ"):  # their cells went to Cyrillic (build.py SPARE_GLYPHS)
            self.widths.pop(code, None)
        self.sticker = 0

    def has(self, ch: str) -> bool:
        return ord(ch) in self.widths

    def text(self, s: str) -> int:
        return sum(self.widths.get(ord(c), 0) for c in s)


def utf16_arg(args: str, skip: int) -> str:
    raw = bytes.fromhex(args)[skip:]
    return raw.decode("utf-16-le", "replace")


def line_width(line: str, font: Font) -> float:
    width, scale, pos = 0.0, 1.0, 0
    for m in TAG.finditer(line):
        width += font.text(line[pos : m.start()]) * scale
        pos = m.end()
        closing, kind, args = m.group(1), f"{m.group(2)}.{m.group(3)}", m.group(4) or ""
        if closing:
            continue
        if kind == "0.2" and len(args) >= 4:
            scale = int.from_bytes(bytes.fromhex(args[:4]), "little") / 100
        elif kind == "2.2":
            width += ICON * scale
        elif kind == "3.1":
            width += font.sticker * scale
        elif kind == "3.2":
            fmt = FORMAT.search(utf16_arg(args, 4))
            digits = int(fmt.group(1)) if fmt and fmt.group(1) else 3
            width += font.text("0" * digits) * scale
    return width + font.text(line[pos:]) * scale


def plain(text: str) -> str:
    return TAG.sub("", text)


def pages(text: str) -> list[list[str]]:
    return [page.split("\n") for page in text.split(PAGE)]


def fixed_tokens(text: str) -> Counter:
    return Counter(m.group(0) for m in TAG.finditer(text) if (m.group(2), m.group(3)) != ("0", "3"))


def colours(text: str) -> int:
    return sum(1 for m in TAG.finditer(text) if (m.group(2), m.group(3)) == ("0", "3"))


def check(report: bool, only: set[str]) -> int:
    font = Font()
    seen = json.loads((ROOT / "src/limits.json").read_text()) if (ROOT / "src/limits.json").exists() else {}
    originals = {p.stem: json.loads(p.read_text()) for p in sorted((ROOT / "work/strings").glob("*.json"))}
    font.sticker = max(
        font.text(plain(v[lang])) for k, v in originals["global"].items() if k.startswith("SL_") for lang in LANGS
    )
    errors: list[str] = []
    unverified: list[str] = []
    tight: list[tuple[float, str, str]] = []
    total = done = 0
    for name, group in originals.items():
        if only and name not in only:
            continue
        entries = json.loads((ROOT / "src/strings" / f"{name}.json").read_text())
        file_limit = max((
            line_width(line, font) for v in group.values() for lang in LANGS
            for page in pages(v[lang] or "") for line in page
        ), default=0)
        if (box := seen.get(name)) is not None:
            file_limit = max(file_limit, box["px"])
        family_limit: dict[str, float] = {}
        for label, v in group.items():
            for lang in LANGS:
                for page in pages(v[lang] or ""):
                    for line in page:
                        w = line_width(line, font)
                        family_limit[family(label)] = max(family_limit.get(family(label), 0), w)
        for label, ua in entries.items():
            total += 1
            if not ua:
                continue
            done += 1
            where = f"{name}:{label}"
            texts = [group[label][lang] or "" for lang in LANGS]
            en = texts[0]
            if fixed_tokens(ua) != fixed_tokens(en):
                errors.append(f"{where}: tags differ from English\n    en: {sorted(fixed_tokens(en).elements())}"
                              f"\n    ua: {sorted(fixed_tokens(ua).elements())}")
            if colours(ua) != colours(en):
                errors.append(f"{where}: {colours(ua)} colour tags, English has {colours(en)}")
            if APOSTROPHE.search(ua):
                errors.append(f"{where}: write the apostrophe as ʼ (U+02BC): {APOSTROPHE.search(ua).group(0)!r}")
            if (m := RUSSIAN.search(plain(ua))) is not None:
                errors.append(f"{where}: Russian, not Ukrainian: {m.group(0)!r}")
            missing = sorted({c for c in plain(ua) if c not in "\n\t" and not font.has(c)})
            if missing:
                errors.append(f"{where}: no glyph for {' '.join(missing)}")

            own_limit = max(line_width(line, font) for t in texts for page in pages(t) for line in page)
            limit = family_limit[family(label)] if name in UI_FILES else max(file_limit, own_limit)
            if (override := seen.get(where)) is not None:
                limit = max(limit, override["px"])
                if "seen" not in override:
                    unverified.append(f"{where}: {override['px']} px - {override['why']}")
            def split_centre(t: str) -> bool:
                return any(line.count("{t:2.1:") != line.count("{/t:2.1}") for page in pages(t) for line in page)
            if split_centre(ua) and not split_centre(en):
                errors.append(f"{where}: a centred line {{t:2.1:...}}...{{/t:2.1}} is split across lines")
            max_lines = max(len(page) for t in texts for page in pages(t))
            for page in pages(ua):
                if len(page) > max_lines:
                    errors.append(f"{where}: {len(page)} lines on a page, originals have at most {max_lines}")
                for i, line in enumerate(page):
                    width = line_width(line, font)
                    if width > limit:
                        errors.append(f"{where}: {width:.0f} px > {limit:.0f} px: {plain(line)!r}")
                    if limit:
                        tight.append((width / limit, where, f"{width:.0f}/{limit:.0f} px  {plain(line)}"))
                    words = plain(line).split()
                    if i < len(page) - 1 and words and words[-1] in HANGING:
                        errors.append(f"{where}: line ends on a one-letter word: {plain(line)!r}")

    for error in errors:
        print(error)
    if unverified:
        print("\nlimits not yet confirmed on screen (src/limits.json):")
        for line in unverified:
            print(f"  {line}")
    print(f"\n{done}/{total} messages translated, {len(errors)} errors")
    if report:
        print("\ntightest lines:")
        for ratio, where, text in sorted(tight, reverse=True)[:30]:
            print(f"  {ratio:5.0%}  {where}  {text}")
    return 1 if errors else 0


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    sys.exit(check("--report" in sys.argv, set(args)))
