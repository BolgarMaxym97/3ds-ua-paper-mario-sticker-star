"""Validate, build and zip the patch for a release.

    .venv/bin/python tools/package.py

Writes dist/3ds-ua-paper-mario-sticker-star-eur-<version>.zip:
    luma/titles/<TID>/...   the patch, ready to drop on the SD card
    README.txt              install / uninstall instructions (src/release/README.txt)
The version comes from VERSION. Nothing is packed if validate.py reports an error.
"""

from __future__ import annotations

import subprocess
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from extract import ROOT, TID  # noqa: E402

REGION = "Європа (EUR)"


def run(*args: str) -> None:
    subprocess.run([sys.executable, *args], cwd=ROOT, check=True)


def pack(version: str) -> Path:
    title = ROOT / "dist/eur/luma/titles" / TID
    readme = (ROOT / "src/release/README.txt").read_text().format(version=version, region=REGION, tid=TID)
    out = ROOT / "dist" / f"3ds-ua-paper-mario-sticker-star-eur-{version}.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted(p for p in title.rglob("*") if p.is_file()):
            z.write(path, path.relative_to(ROOT / "dist/eur").as_posix())
        z.writestr("README.txt", readme.replace("\n", "\r\n"))  # readable in Notepad too
    return out


def main() -> None:
    version = (ROOT / "VERSION").read_text().strip()
    run("tools/validate.py")
    run("tools/build.py")
    out = pack(version)
    print(f"{out.relative_to(ROOT)}: {out.stat().st_size} bytes")


if __name__ == "__main__":
    main()
