"""Print a message file's English text for translating, one message per line.

    .venv/bin/python tools/dev/show.py <file> [--fr]     # e.g. global; --fr adds the French

Untranslated messages only; labels whose English is empty are not in work/strings at all.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    name = sys.argv[1]
    group = json.loads((ROOT / "work/strings" / f"{name}.json").read_text())
    done = json.loads((ROOT / "src/strings" / f"{name}.json").read_text())
    for label, v in group.items():
        if done.get(label):
            continue
        print(f"{label}\t{json.dumps(v['en'], ensure_ascii=False)}")
        if "--fr" in sys.argv:
            print(f"  fr\t{json.dumps(v['fr'], ensure_ascii=False)}")


if __name__ == "__main__":
    main()
