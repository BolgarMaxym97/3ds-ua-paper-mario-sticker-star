"""Write an Azahar TAS movie (.ctm) that plays a scripted button sequence.

Azahar ignores synthetic key presses on this Mac, but it replays a movie given with
`--movie-play`, so screen checks drive the game with a generated movie instead.

A .ctm is a 256-byte header and then one 7-byte ControllerState per input poll, in the
order the emulated HID service polls: pad (type 0: buttons u16, circle pad x s16, y s16),
touch (type 1: x u16, y u16, valid u8) and whatever else the game turns on (Samus Returns:
type 5, the extra HID / Circle Pad Pro poll, after every 4-5 pads) - after every pad poll
comes a touch poll. Playback reads the entries blindly in that order, so the type sequence
must be the one the game would produce (Sticker Star: types 2 and 3, accelerometer and
gyroscope, besides pad and touch). It is taken from an empty recording of the game
(work/emu/template.ctm, `azahar --movie-record`, ~40 s) and extended past its end with the
polling period found at its tail.

Script, one step per line (blank lines and # comments ignored):
    wait 2.5            nothing pressed for 2.5 s
    press A             press and release (6 polls held, 20 released)
    press A 3           three times
    hold DOWN 0.4       hold a button / stick direction for 0.4 s
    tap 160 120         touch the bottom screen at (x, y), 320x240
    tap 160 120 0.6     ...and keep touching for 0.6 s (items in the menus want a long touch)
"""

from __future__ import annotations

import struct
from pathlib import Path

HEADER = 256
ENTRY = 7
PAD, TOUCH, ACCEL = 0, 1, 2
POLLS_PER_SECOND = 234
TAIL = 2000  # entries at the end of the template a polling period has to explain
STICK = 0x9C  # full circle pad deflection

BUTTONS = {
    "A": 1 << 0, "B": 1 << 1, "SELECT": 1 << 2, "START": 1 << 3,
    "DRIGHT": 1 << 4, "DLEFT": 1 << 5, "DUP": 1 << 6, "DDOWN": 1 << 7,
    "R": 1 << 8, "L": 1 << 9, "X": 1 << 10, "Y": 1 << 11,
}
STICKS = {"UP": (0, STICK), "DOWN": (0, -STICK), "LEFT": (-STICK, 0), "RIGHT": (STICK, 0)}
PRESS_HELD, PRESS_GAP = 6, 20


def frames(script: str) -> list[tuple[int, int, int, tuple[int, int] | None]]:
    """One (buttons, stick x, stick y, touch) per pad poll."""
    out: list[tuple[int, int, int, tuple[int, int] | None]] = []
    idle = (0, 0, 0, None)
    for raw in script.splitlines():
        words = raw.split("#")[0].split()
        if not words:
            continue
        op, args = words[0].lower(), words[1:]
        if op == "wait":
            out += [idle] * round(float(args[0]) * POLLS_PER_SECOND)
        elif op == "press":
            state = _state(args[0])
            out += ([state] * PRESS_HELD + [idle] * PRESS_GAP) * (int(args[1]) if len(args) > 1 else 1)
        elif op == "hold":
            out += [_state(args[0])] * round(float(args[1]) * POLLS_PER_SECOND) + [idle] * PRESS_GAP
        elif op == "tap":
            held = round(float(args[2]) * POLLS_PER_SECOND) if len(args) > 2 else PRESS_HELD * 2
            out += [(0, 0, 0, (int(args[0]), int(args[1])))] * held + [idle] * PRESS_GAP
        else:
            raise ValueError(f"unknown step: {raw!r}")
    return out


def _state(name: str) -> tuple[int, int, int, None]:
    name = name.upper()
    if name in STICKS:
        return (0, *STICKS[name], None)
    return (BUTTONS[name], 0, 0, None)


def write(template: Path, script: str, out: Path, tail_seconds: float = 600) -> float:
    """Write the movie; returns its length in seconds."""
    data = template.read_bytes()
    types = [data[i] for i in range(HEADER, len(data), ENTRY)]
    inputs = frames(script)
    total_pads = len(inputs) + round(tail_seconds * POLLS_PER_SECOND)
    types = _extend(types, total_pads)

    body = bytearray()
    pad = 0
    for kind in types:
        buttons, x, y, touch = inputs[pad] if pad < len(inputs) else (0, 0, 0, None)
        if kind == PAD:
            body += struct.pack("<BHhh", PAD, buttons, x, y)
            pad += 1
        elif kind == TOUCH:
            # the touch poll belongs to the pad poll just before it
            tx, ty = touch if touch else (0, 0)
            body += struct.pack("<BHHB", TOUCH, tx, ty, 1 if touch else 0) + b"\0"
        else:
            body += bytes([kind]) + bytes(ENTRY - 1)

    header = bytearray(data[:HEADER])
    struct.pack_into("<Q", header, 84, total_pads)
    out.write_bytes(bytes(header) + bytes(body))
    return total_pads / POLLS_PER_SECOND


def _extend(types: list[int], pads: int) -> list[int]:
    """The recorded type order, continued past its end with the game's own polling rhythm."""
    have = types.count(PAD)
    if have >= pads:
        cut = [i for i, t in enumerate(types) if t == PAD][pads]
        return types[:cut]
    pad_positions = [i for i, t in enumerate(types) if t == PAD]
    end = pad_positions[-1]
    body = types[:end]
    # the shortest cycle, starting at a pad poll, that the last TAIL entries repeat
    for start in reversed(pad_positions[:-1]):
        cycle = types[start:end]
        period = len(cycle)
        if period * 4 > TAIL:
            break
        tail = types[end - TAIL : end]
        if all(t == cycle[(i - (TAIL % period)) % period] for i, t in enumerate(tail)):
            while body.count(PAD) < pads:
                body += cycle
            return body
    # no exact cycle (Samus Returns: one extra poll per ~4.27 pads, drifting): keep each
    # pad + touch pair and add the other polls at the rate the whole recording has
    extras = [t for t in types if t not in (PAD, TOUCH)]
    if len(set(extras)) != 1:
        # several extra polls (Sticker Star: accelerometer and gyroscope, each on its own
        # drifting rhythm): repeat the recorded tail as it is, starting at a pad poll
        chunk = types[next(p for p in pad_positions if p >= end - TAIL) : end]
        while body.count(PAD) < pads:
            body += chunk
        return body
    rate, debt = len(extras) / have, 0.0
    count = body.count(PAD)
    while count < pads:
        body += [PAD, TOUCH]
        count += 1
        debt += rate
        if debt >= 1:
            body.append(extras[0])
            debt -= 1
    return body
