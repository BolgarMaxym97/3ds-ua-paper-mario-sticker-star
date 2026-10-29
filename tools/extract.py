"""Extract game messages into editable translation files.

    .venv/bin/python tools/extract.py

Paper Mario: Sticker Star keeps its text in plain MSBT files, one folder per language:
romfs/messages/EU_English/<name>.msbt. Every file is translated on its own:

    src/strings/<name>.json    {label: ua} - the only thing committed
    work/strings/<name>.json   {label: {"en", "fr", "de", "es", "it", "ua"}} - the originals to
                               translate from; Nintendo's text, so it stays in the gitignored work/

Existing "ua" values are kept, so re-running after a translation pass is safe. Labels whose
English text is empty are left out - there is nothing to translate.
MSBT control tags appear as {t:group.type:hex} / {/t:group.type} tokens and must be kept in "ua".
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import msbt  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
TID = "00040000000A5F00"
MESSAGES = "messages"
LANG = "EU_English"
OTHERS = {"fr": "EU_French", "de": "EU_German", "es": "EU_Spanish", "it": "EU_Italian"}


def romfs() -> Path:
    return ROOT / "work" / TID / "romfs"


def message_files(lang: str = LANG) -> list[Path]:
    return sorted((romfs() / MESSAGES / lang).glob("*.msbt"))


def labelled(m: msbt.Msbt) -> dict[str, str]:
    return {label: m.texts[index] for label, index in sorted(m.labels.items(), key=lambda kv: kv[1])}


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def main() -> None:
    total = 0
    for path in message_files():
        en = {label: text for label, text in labelled(msbt.parse(path.read_bytes())).items() if text}
        others = {
            code: labelled(msbt.parse((romfs() / MESSAGES / folder / path.name).read_bytes()))
            for code, folder in OTHERS.items()
        }
        out = ROOT / "src/strings" / f"{path.stem}.json"
        old = json.loads(out.read_text()) if out.exists() else {}
        ua = {label: old.get(label, "") for label in en}
        write_json(out, ua)
        write_json(
            ROOT / "work/strings" / f"{path.stem}.json",
            {
                label: {"en": text, **{code: texts.get(label, "") for code, texts in others.items()}, "ua": ua[label]}
                for label, text in en.items()
            },
        )
        total += len(en)
    print(f"src/strings: {len(message_files())} files, {total} messages")


if __name__ == "__main__":
    main()
