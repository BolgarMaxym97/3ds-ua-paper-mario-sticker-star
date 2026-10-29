"""Merge a batch of translations into src/strings.

    .venv/bin/python tools/dev/merge.py <batch.json>      # {file: {label: ua}}

The key "auto" instead of a file name puts each label into the file that has it.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    batch = json.loads(Path(sys.argv[1]).read_text())
    for label, ua in batch.pop("auto", {}).items():
        owners = [p.stem for p in (ROOT / "src/strings").glob("*.json") if label in json.loads(p.read_text())]
        if len(owners) != 1:
            sys.exit(f"auto: label {label} is in {owners or 'no file'}")
        batch.setdefault(owners[0], {})[label] = ua
    for name, new in batch.items():
        src = ROOT / "src/strings" / f"{name}.json"
        entries = json.loads(src.read_text())
        unknown = sorted(set(new) - set(entries))
        if unknown:
            sys.exit(f"{name}: unknown labels {unknown}")
        entries.update(new)
        src.write_text(json.dumps(entries, ensure_ascii=False, indent=2) + "\n")
        print(f"{name}: +{len(new)}")


if __name__ == "__main__":
    main()
