"""Re-wrap translated messages that break the width or one-letter-word rules.

    .venv/bin/python tools/dev/wrap.py <file> [label ...]    # all failing messages of the file if no labels

Words that do not fit (or a one-letter word at a line end) move to the start of the next
line, keeping the translator's own breaks; only when a page then has too many lines is it
joined into one line and wrapped greedily at the message's limit (the one validate.py uses). A message is
written back only if every page then fits in as many lines as the originals allow; the
rest are printed for a manual rewrite, and so is every message with centred lines
({t:2.1:...}...{/t:2.1}), whose tag pairs must not be split across lines.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import validate as v  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


def wrap(page: str, font: v.Font, limit: float) -> list[str]:
    words = page.replace("\n", " ").split(" ")
    lines: list[str] = []
    cur: list[str] = []
    for word in words:
        if not word:
            continue
        trial = " ".join(cur + [word])
        if cur and v.line_width(trial, font) > limit:
            carry = []
            while cur and v.plain(cur[-1]) in v.HANGING:
                carry.insert(0, cur.pop())
            lines.append(" ".join(cur))
            cur = carry + [word]
        else:
            cur.append(word)
    lines.append(" ".join(cur))
    return lines


def push_forward(page: str, font: v.Font, limit: float) -> list[str]:
    """Keep the translator's line breaks; only move words that do not fit (or a one-letter
    word at a line end) to the start of the next line."""
    lines = page.split("\n")
    i = 0
    while i < len(lines):
        words = lines[i].split(" ")
        moved: list[str] = []
        while len(words) > 1 and (
            v.line_width(" ".join(words), font) > limit or v.plain(words[-1]) in v.HANGING
        ):
            moved.insert(0, words.pop())
        lines[i] = " ".join(words)
        if moved:
            if i + 1 < len(lines):
                lines[i + 1] = " ".join(moved + [lines[i + 1]])
            else:
                lines.append(" ".join(moved))
        i += 1
    return lines


def main() -> None:
    name, wanted = sys.argv[1], set(sys.argv[2:])
    font = v.Font()
    originals = {p.stem: json.loads(p.read_text()) for p in (ROOT / "work/strings").glob("*.json")}
    font.sticker = max(font.text(v.plain(x[lang])) for k, x in originals["global"].items()
                       if k.startswith("SL_") for lang in v.LANGS)
    group = originals[name]
    seen = json.loads((ROOT / "src/limits.json").read_text())
    file_limit = max(v.line_width(line, font) for x in group.values() for lang in v.LANGS
                     for page in v.pages(x[lang] or "") for line in page)
    if name in seen:
        file_limit = max(file_limit, seen[name]["px"])
    family: dict[str, float] = {}
    for label, x in group.items():
        for lang in v.LANGS:
            for page in v.pages(x[lang] or ""):
                for line in page:
                    family[v.family(label)] = max(family.get(v.family(label), 0), v.line_width(line, font))
    src = ROOT / "src/strings" / f"{name}.json"
    entries = json.loads(src.read_text())
    for label, ua in entries.items():
        if not ua or (wanted and label not in wanted):
            continue
        texts = [group[label][lang] or "" for lang in v.LANGS]
        own = max(v.line_width(line, font) for t in texts for page in v.pages(t) for line in page)
        limit = family[v.family(label)] if name in v.UI_FILES else max(file_limit, own)
        if f"{name}:{label}" in seen:
            limit = max(limit, seen[f"{name}:{label}"]["px"])
        max_lines = max(len(page) for t in texts for page in v.pages(t))
        bad = any(v.line_width(line, font) > limit for page in v.pages(ua) for line in page) or any(
            i < len(page) - 1 and v.plain(line).split() and v.plain(line).split()[-1] in v.HANGING
            for page in v.pages(ua) for i, line in enumerate(page))
        if not bad and not wanted:
            continue
        if "{t:2.1:" in ua:  # centred lines: each tag pair must stay on its own line
            print(f"MANUAL {label} (centred lines): {ua!r}")
            continue
        pages = [push_forward(page, font, limit) for page in ua.split(v.PAGE)]
        if not all(len(p) <= max_lines for p in pages):
            pages = [wrap(page, font, limit) for page in ua.split(v.PAGE)]
        if all(len(p) <= max_lines for p in pages):
            entries[label] = v.PAGE.join("\n".join(p) for p in pages)
            print(f"wrapped {label}")
        else:
            print(f"TOO LONG {label} ({max(map(len, pages))} > {max_lines} lines): {ua!r}")
    src.write_text(json.dumps(entries, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
