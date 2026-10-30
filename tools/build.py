"""Build the Luma patch from the translation, the glyphs and the pictures.

    .venv/bin/python tools/build.py [--repack]

Reads the user's own romfs dump (work/<TID>/romfs) and ships only the files it changes.
Output: dist/eur/luma/titles/<TID>/
    ua/messages/EU_English/<name>.msbt      every message file with a translated message
    ua/Font/pop_*.bcfnz                     the fonts, once src/glyphs/<font>/ has glyphs to add
    ua/Lang/EUR_en*.bin,                    the picture packs, once src/textures/<pack>/<texture>.png
    ua/NWTexture/EUR_en*.bin                replaces one of their textures
    ua/Effect/main/EUR_en.bctez             the action badges and speech bubbles
    code.ips                                makes the game read exactly those over its RomFS
                                            (codepatch.py); not a romfs/ folder - Luma's LayeredFS
                                            slows every load
    locale.txt                              forces the game onto English - the slot the Ukrainian
                                            text replaces - whatever the console's language is

A message with no translation yet keeps its English text, so the patch can be tested while
the translation is done batch by batch; validate.py reports what is left.

--repack writes the fonts and both packs even when nothing in them changes - rebuilt and
recompressed by our own code - to check that the game takes what these tools write.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
import bcfnt  # noqa: E402
import blz  # noqa: E402
import cgfx  # noqa: E402
import codepatch  # noqa: E402
import langpack  # noqa: E402
import msbt  # noqa: E402
from extract import LANG, MESSAGES, ROOT, TID, romfs  # noqa: E402

LOCALE = "EUR EN"
FONTS = ("pop_120px", "pop_240px")
PACKS = ("Lang", "NWTexture")


def translate(raw: bytes, entries: dict[str, str]) -> bytes:
    m = msbt.parse(raw)
    unknown = set(entries) - set(m.labels)
    if unknown:
        raise SystemExit(f"labels not in the game's MSBT: {sorted(unknown)}")
    for label, ua in entries.items():
        m.texts[m.labels[label]] = ua
    return msbt.build(m)


def build_messages() -> dict[str, bytes]:
    out = {}
    for path in sorted((ROOT / "src/strings").glob("*.json")):
        entries = {label: ua for label, ua in json.loads(path.read_text()).items() if ua}
        if entries:
            rel = f"{MESSAGES}/{LANG}/{path.stem}.msbt"
            out[rel] = translate((romfs() / rel).read_bytes(), entries)
    return out


# Symbols no message of any language uses (checked against work/strings).
SPARE_GLYPHS = "¤¦¯¸Þþ"


def load_glyphs(folder: Path) -> dict[int, tuple[list[list], int, int, int]]:
    meta = json.loads((folder / "metrics.json").read_text())
    out = {}
    for key, m in meta.items():
        img = Image.open(folder / f"{key}.png").convert("L")
        rows = [[img.getpixel((x, y)) // 17 for x in range(img.width)] for y in range(img.height)]
        out[int(key, 16)] = (rows, m["left"], m["glyph_width"], m["char_width"])
    return out


def build_fonts(repack: bool) -> dict[str, bytes]:
    out = {}
    for name in FONTS:
        rel = f"Font/{name}.bcfnz"
        folder = ROOT / "src/glyphs" / name
        has_glyphs = (folder / "metrics.json").exists()
        if not (has_glyphs or repack):
            continue
        font = bcfnt.parse(blz.decompress((romfs() / rel).read_bytes()))
        if has_glyphs:
            # pop_120px has 39 free cells for 44 letters, and the game draws nothing
            # sensible from a second sheet: the rest go where unused symbols were
            bcfnt.add_glyphs(font, load_glyphs(folder), spare=tuple(map(ord, SPARE_GLYPHS)))
            for alias, source in json.loads((folder.parent / "aliases.json").read_text()).items():
                font.cmap[ord(alias)] = font.cmap[ord(source)]
        out[rel] = blz.compress(bcfnt.build(font))
    return out


def build_packs(repack: bool) -> dict[str, bytes]:
    out = {}
    for pack in PACKS:
        pictures = {png.stem: png for png in sorted((ROOT / "src/textures" / pack).glob("*.png"))}
        if not (pictures or repack):
            continue
        entries = langpack.load(romfs() / pack)
        for entry in entries:
            plain = entry.cgfx()
            mine = [t.name for t in cgfx.textures(plain) if t.name in pictures]
            for name in mine:
                plain = cgfx.write(plain, name, Image.open(pictures.pop(name)))
            if mine or repack:
                entry.replace(plain)
        if pictures:
            raise SystemExit(f"{pack}: no texture named {sorted(pictures)}")
        info, data = langpack.build(entries)
        out[f"{pack}/EUR_en_info.bin"] = info
        out[f"{pack}/EUR_en.bin"] = data
    return out


def build_cgfx_files() -> dict[str, bytes]:
    """Textures of single BLZ-compressed CGFX files: src/textures/<romfs path>/<texture>.png
    (Effect/main/EUR_en.bctez - the action badges and speech bubbles)."""
    out = {}
    base = ROOT / "src/textures"
    for folder in sorted({png.parent for png in base.rglob("*.png")}):
        rel = folder.relative_to(base).as_posix()
        if rel.split("/")[0] in PACKS or rel == "fonts":
            continue
        data = blz.decompress((romfs() / rel).read_bytes())
        names = {t.name for t in cgfx.textures(data)}
        for png in sorted(folder.glob("*.png")):
            if png.stem not in names:
                raise SystemExit(f"{rel}: no texture named {png.stem}")
            data = cgfx.write(data, png.stem, Image.open(png))
        out[rel] = blz.compress(data)
    return out


def main() -> None:
    repack = "--repack" in sys.argv
    title = ROOT / "dist/eur/luma/titles" / TID
    if title.exists():
        shutil.rmtree(title)
    outputs = build_messages() | build_fonts(repack) | build_packs(repack) | build_cgfx_files()
    for rel, data in outputs.items():
        dst = title / codepatch.SD_DIR / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(data)
        original = (romfs() / rel).stat().st_size
        grown = f"  (+{len(data) - original} over the original)" if len(data) > original else ""
        print(f"{dst.relative_to(ROOT)}: {len(data)} bytes{grown}")
    (title / "code.ips").write_bytes(codepatch.build(list(outputs)))
    print(f"{(title / 'code.ips').relative_to(ROOT)}: selective RomFS redirection")
    (title / "locale.txt").write_text(LOCALE + "\n")
    print(f"{(title / 'locale.txt').relative_to(ROOT)}: {LOCALE}")


if __name__ == "__main__":
    main()
