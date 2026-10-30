"""Drive the Azahar emulator for screen checks of the patch (macOS, local testing only).

    .venv/bin/python tools/emu/azahar.py install                  # code.ips -> exefs mod, ua/ -> emulated SD
    .venv/bin/python tools/emu/azahar.py play <script> <out_dir> name@seconds...
    .venv/bin/python tools/emu/azahar.py shot out.png             # screenshot now, both screens 400x480
    .venv/bin/python tools/emu/azahar.py stop

`play` turns a button script (see movie.py) into a TAS movie, boots work/<TID>/game.cxi
with `--movie-play`, and saves a screenshot named `name.png` at each given second of
emulated play. Azahar does not react to synthetic key presses here, so a movie is the
only way to press buttons - and it touches nothing on the desktop.

The emulator folder is $AZAHAR_DIR (default: azahar-macos-universal-2126.2 next to the
project). Its ~/Library/Application Support/Azahar/config/qt-config.ini needs
enable_rpc_server=true (screenshots through scripting/AzaharRPC.py) and confirmClose=false
(restarts without a dialog). Time zero is the first RPC interval with game frames; the
movie starts with emulation too, so the offsets line up to within a fraction of a second.
Button scripts live in tools/emu/scripts/.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE))
import movie  # noqa: E402

TID = "00040000000A5F00"
AZAHAR = Path(os.environ.get("AZAHAR_DIR", ROOT.parent / "azahar-macos-universal-2126.2"))
DATA = Path.home() / "Library/Application Support/Azahar"
MODS = DATA / "load/mods" / TID
SD_TITLE = DATA / "sdmc/luma/titles" / TID
TEMPLATE = ROOT / "work/emu/template.ctm"
MOVIE = ROOT / "work/emu/play.ctm"

sys.path.insert(0, str(AZAHAR / "scripting"))
from AzaharRPC import AzaharRPC  # noqa: E402


def install() -> None:
    """code.ips as an exefs mod, the files where the patched code looks: the emulated SD card."""
    src = ROOT / "dist/eur/luma/titles" / TID
    for old in (MODS, SD_TITLE):
        if old.exists():
            shutil.rmtree(old)
    (MODS / "exefs").mkdir(parents=True)
    shutil.copy(src / "code.ips", MODS / "exefs/code.ips")
    shutil.copytree(src / "ua", SD_TITLE / "ua")
    print(f"installed {src.relative_to(ROOT)} -> {MODS}, {SD_TITLE}")


def stop() -> None:
    subprocess.run(["pkill", "-9", "-f", "Azahar.app/Contents/MacOS/azahar"], check=False)
    time.sleep(2)


def boot(*args: str) -> float:
    """Start the game; returns the moment emulation answered over RPC."""
    stop()
    # Through the bundle: run directly, Azahar stops at a modal warning instead of booting.
    subprocess.run(
        ["open", "-a", str(AZAHAR / "Azahar.app"), "--args", *args, str(ROOT / "work" / TID / "game.cxi")],
        check=True,
    )
    # The RPC server answers as soon as the app is up, seconds before the game runs; the
    # first interval with game frames is the start the movie is timed against.
    rpc = AzaharRPC(timeout=1, retries=1)
    deadline = time.time() + 60
    while time.time() < deadline:
        try:
            stats = rpc.perf_stats(reset=True)
            if stats and stats["game_fps"] > 0:
                return time.time()
        except (TimeoutError, OSError, RuntimeError):
            pass
        time.sleep(0.1)
    raise SystemExit("Azahar did not start")


def shot(path: str) -> None:
    AzaharRPC(timeout=10).save_screenshot(path)
    print(path)


def play(script: str, out_dir: str, *marks: str) -> None:
    length = movie.write(TEMPLATE, Path(script).read_text(), MOVIE)
    shots = sorted((float(at), name) for name, _, at in (mark.partition("@") for mark in marks))
    if shots and shots[-1][0] > length:
        raise SystemExit(f"last shot at {shots[-1][0]} s, movie is {length:.0f} s")
    start = boot("-p", str(MOVIE))
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    for at, name in shots:
        time.sleep(max(0.0, start + at - time.time()))
        shot(str(Path(out_dir) / f"{name}.png"))


def main() -> None:
    command, *args = sys.argv[1:]
    {"install": install, "play": play, "shot": shot, "stop": stop}[command](*args)


if __name__ == "__main__":
    main()
