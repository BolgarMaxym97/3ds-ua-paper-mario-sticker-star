"""Backward LZ (BLZ) decompression - the ExeFS .code compression of 3DS titles.

The compressed block sits at the end of the file and is decoded back to front; the last 8
bytes are its footer:

    u32 (headerLength << 24) | compressedLength
    u32 extra                  how much longer the decompressed file is

Each flag byte drives 8 steps, high bit first: 0 copies one literal byte, 1 reads a
little-endian u16 - (length - 3) << 12 | (displacement - 3) - and copies that many bytes
from `displacement` bytes further on in the output.

Everything before the compressed block is copied as it is, and the footer's compressedLength
counts the block, the 0xFF padding and the footer. Sticker Star compresses all its `*z` files
(fonts, CGFX, darc) this way; the game decompresses them in place, so `compress` keeps the
reader from ever overtaking the writer.
"""

from __future__ import annotations

import struct


def decompress(data: bytes) -> bytes:
    """Decoded in place, as the game does it: the compressed bytes are read from the same
    buffer the output is written to, so a stream that lets the writer overtake the reader
    comes out wrong here too."""
    footer, extra = struct.unpack_from("<II", data, len(data) - 8)
    header, compressed = footer >> 24, footer & 0xFFFFFF
    out = bytearray(len(data) + extra)
    out[: len(data)] = data
    src, dst, stop = len(data) - header, len(out), len(data) - compressed
    while src > stop:
        src -= 1
        flags = out[src]
        for _ in range(8):
            if src <= stop:
                break
            if flags & 0x80:
                src -= 2
                pair = out[src] | out[src + 1] << 8
                count, disp = (pair >> 12) + 3, (pair & 0xFFF) + 3
                for _ in range(count):
                    dst -= 1
                    out[dst] = out[dst + disp]
            else:
                src -= 1
                dst -= 1
                out[dst] = out[src]
            flags <<= 1
    return bytes(out)


MIN_MATCH, MAX_MATCH = 3, 18
MIN_DISP, MAX_DISP = 3, 0x1002
CHAIN = 128  # match candidates tried per position


def compress(data: bytes) -> bytes:
    """BLZ-compress `data`; `decompress(compress(data)) == data`.

    The data is compressed back to front - as an LZ stream over the reversed bytes - and
    the stream is cut where it saves the most. That cut is also the in-place safe one:
    the reader stays ahead of the writer exactly while every earlier cut saved less.
    """
    rev = data[::-1]
    n = len(rev)
    tokens = _tokens(rev)
    out = bytearray()
    best_gain, best = 0, (0, 0)  # (stream bytes, input bytes) at the best cut
    pos = 0
    for i, (length, disp) in enumerate(tokens):
        if i % 8 == 0:
            flag_at = len(out)
            out.append(0)
        if disp:
            pair = (length - MIN_MATCH) << 12 | (disp - MIN_DISP)
            out[flag_at] |= 0x80 >> (i % 8)
            out += bytes((pair >> 8, pair & 0xFF))
        else:
            out.append(rev[pos])
        pos += length
        if pos - len(out) > best_gain:
            best_gain, best = pos - len(out), (len(out), pos)
    stream, consumed = best
    raw = data[: n - consumed]
    block = bytes(out[:stream])[::-1]
    pad = -(len(raw) + len(block)) % 4
    header = pad + 8
    total = len(raw) + len(block) + header
    footer = struct.pack("<II", header << 24 | (len(block) + header), n - total)
    if best_gain <= header:
        raise ValueError("data does not compress")
    return raw + block + b"\xff" * pad + footer


def _tokens(rev: bytes) -> list[tuple[int, int]]:
    """Greedy LZ with one-step lazy matching: (length, displacement), displacement 0 = literal."""
    heads: dict[bytes, list[int]] = {}
    n = len(rev)

    def longest(p: int) -> tuple[int, int]:
        best_len, best_disp = 0, 0
        limit = min(MAX_MATCH, n - p)
        if limit < MIN_MATCH:
            return 0, 0
        for q in reversed(heads.get(rev[p : p + MIN_MATCH], ())[-CHAIN:]):
            disp = p - q
            if disp > MAX_DISP:
                break
            if disp < MIN_DISP:
                continue
            k = MIN_MATCH
            while k < limit and rev[q + k] == rev[p + k]:
                k += 1
            if k > best_len:
                best_len, best_disp = k, disp
                if k == limit:
                    break
        return best_len, best_disp

    def insert(p: int) -> None:
        if p + MIN_MATCH <= n:
            heads.setdefault(rev[p : p + MIN_MATCH], []).append(p)

    tokens: list[tuple[int, int]] = []
    p = 0
    while p < n:
        length, disp = longest(p)
        if length >= MIN_MATCH and p + 1 < n:
            insert(p)
            nxt, _ = longest(p + 1)
            if nxt > length:
                tokens.append((1, 0))
                p += 1
                continue
        else:
            insert(p)
        if length >= MIN_MATCH:
            tokens.append((length, disp))
            for q in range(p + 1, p + length):
                insert(q)
            p += length
        else:
            tokens.append((1, 0))
            p += 1
    return tokens
