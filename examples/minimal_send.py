#!/usr/bin/env python3
# Copyright (C) 2026 LaskaKit
# SPDX-License-Identifier: GPL-3.0-or-later
"""Minimal, self-contained example of the LED badge USB protocol.

Sends a picture drawn as ASCII art to a badge (USB 0416:5020). It does not use the rest
of this repository: copy it into your own project as a starting point.

* Linux: needs only the Python standard library (writes to /dev/hidrawN).
  Give your user access with the udev rule from the repository (99-led-badge.rules).
* Windows / macOS: pip install hidapi

Usage:
    python3 minimal_send.py             # send to the first badge found
    python3 minimal_send.py --dry-run   # print the bytes instead

See PROTOCOL.md for the full description.

Copyright (C) 2026 LaskaKit. Licensed under the GNU GPL v3 or later; see LICENSE.
"""

import datetime
import glob
import os
import sys

VID, PID = 0x0416, 0x5020
ROWS = 11

# One message, 11 rows high. '#' = LED on. Width is padded to a multiple of 8 columns.
PICTURE = """
.......................
.#...#..###..#.........
.#...#...#...#.........
.#...#...#...#.........
.#####...#...#.........
.#...#...#.............
.#...#...#...#.........
.#...#..###..#.........
.......................
.......................
.......................
"""

MODE_STILL = 4      # 0 left, 1 right, 2 up, 3 down, 4 still, 5 animation, 6 drop, 7 curtain, 8 laser
SPEED = 4           # 1 (slow) .. 8 (fast)
BRIGHTNESS = 0      # 0 = 100%, 1 = 75%, 2 = 50%, 3 = 25%


def picture_to_columns(art: str):
    """Return the bitmap as column groups: for each 8-column group, ROWS bytes (MSB = leftmost)."""
    rows = [line for line in art.strip().splitlines()]
    assert len(rows) == ROWS, f"picture must have {ROWS} rows"
    width = (max(len(r) for r in rows) + 7) // 8 * 8
    rows = [r.ljust(width, ".") for r in rows]
    data = bytearray()
    for group in range(width // 8):
        for row in rows:
            byte = 0
            for bit in range(8):
                byte = (byte << 1) | (row[group * 8 + bit] == "#")
            data.append(byte)
    return width // 8, bytes(data)


def build_stream(messages):
    """messages: list of up to 8 dicts with keys groups, data, mode, speed, flash, border."""
    now = datetime.datetime.now()
    h = bytearray(b"wang")
    h += bytes([0, (BRIGHTNESS << 4) & 0xF0])
    h.append(sum(1 << i for i, m in enumerate(messages) if m.get("flash")))
    h.append(sum(1 << i for i, m in enumerate(messages) if m.get("border")))
    for i in range(8):
        m = messages[i] if i < len(messages) else {"mode": 0, "speed": 4}
        h.append((m["mode"] & 0x0F) | (((m["speed"] - 1) & 7) << 4))
    for i in range(8):
        n = messages[i]["groups"] if i < len(messages) else 0
        h += n.to_bytes(2, "big")
    h += bytes(6)                                   # bytes 32-37: unused/address fields
    h += bytes([now.year // 100, now.month, now.day, now.hour, now.minute, now.second])
    h += bytes(64 - len(h))                         # pad header to 64 bytes
    return bytes(h) + b"".join(m["data"] for m in messages)


def reports(stream: bytes):
    for i in range(0, len(stream), 64):
        chunk = stream[i:i + 64]
        yield chunk + bytes(64 - len(chunk))


def send_linux(stream: bytes) -> None:
    for node in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        with open(os.path.join(node, "device", "uevent")) as fh:
            if "HID_ID=0003:00000416:00005020" in fh.read().upper():
                path = "/dev/" + os.path.basename(node)
                break
    else:
        sys.exit("No badge found.")
    fd = os.open(path, os.O_WRONLY)
    try:
        for rep in reports(stream):
            os.write(fd, b"\x00" + rep)             # report ID 0, then 64 bytes
    finally:
        os.close(fd)


def send_hidapi(stream: bytes) -> None:
    import hid                                      # pip install hidapi
    dev = hid.device()
    dev.open(VID, PID)
    try:
        for rep in reports(stream):
            dev.write(b"\x00" + rep)
    finally:
        dev.close()


def main():
    groups, data = picture_to_columns(PICTURE)
    stream = build_stream([{"groups": groups, "data": data, "mode": MODE_STILL, "speed": SPEED}])
    if "--dry-run" in sys.argv:
        for i in range(0, len(stream), 16):
            print(f"{i:06x}  " + " ".join(f"{b:02x}" for b in stream[i:i + 16]))
        return
    if sys.platform.startswith("linux"):
        send_linux(stream)
    else:
        send_hidapi(stream)
    print("Sent.")


if __name__ == "__main__":
    main()
