"""Pixel width of strings in the dialog font (pop_120px, with the new letters).

    .venv/bin/python tools/dev/width.py "Блискучий стрибок" "Сяйний стрибок"
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from validate import Font, line_width  # noqa: E402


def main() -> None:
    font = Font()
    for s in sys.argv[1:]:
        print(f"{line_width(s, font):5.0f}  {s}")


if __name__ == "__main__":
    main()
