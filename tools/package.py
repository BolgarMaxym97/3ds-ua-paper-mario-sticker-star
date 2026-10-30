"""Validate, build and zip the patch for a release.

    .venv/bin/python tools/package.py

Writes dist/3ds-ua-paper-mario-sticker-star-eur-<version>.zip:
    luma/titles/<TID>/...   the patch, ready to drop on the SD card
    README.txt              install / uninstall instructions (src/release/README.txt)
and dist/hub/<version>/eur.zip for 3DS UA Hub (3ds-ua-hub/docs/FILLING.md):
    code.ips, locale.txt, ua/...   what goes inside luma/titles/<TID>/
    check.txt                      sha256 of the original game files the patch replaces
The hub zip has fixed dates, so its sha256 stays the same across rebuilds.
The version comes from VERSION. Nothing is packed if validate.py reports an error.
"""

from __future__ import annotations

import hashlib
import subprocess
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import codepatch  # noqa: E402
from extract import ROOT, TID, romfs  # noqa: E402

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


def pack_hub(version: str) -> Path:
    title = ROOT / "dist/eur/luma/titles" / TID
    files = sorted(p for p in title.rglob("*") if p.is_file())
    files_dir = title / codepatch.SD_DIR
    check = "".join(
        f"{hashlib.sha256((romfs() / rel).read_bytes()).hexdigest()}  romfs/{rel.as_posix()}\n"
        for rel in (p.relative_to(files_dir) for p in files if p.is_relative_to(files_dir))
    )
    out = ROOT / "dist/hub" / version / "eur.zip"
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in [*((p.relative_to(title).as_posix(), p.read_bytes()) for p in files), ("check.txt", check.encode())]:
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data)
    return out


def main() -> None:
    version = (ROOT / "VERSION").read_text().strip()
    run("tools/validate.py")
    run("tools/build.py")
    for out in (pack(version), pack_hub(version)):
        print(f"{out.relative_to(ROOT)}: {out.stat().st_size} bytes, sha256 {hashlib.sha256(out.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
