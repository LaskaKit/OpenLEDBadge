# Copyright (C) 2026 LaskaKit
# SPDX-License-Identifier: GPL-3.0-or-later
import datetime as dt
import os


os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from ledbadge.core import protocol, storage
from ledbadge.core.icons import ICON_KEYS, _PARSED, icon_rows
from ledbadge.core.model import RED, WHITE, YELLOW, Bitmap, Project, default_project

NOW = dt.datetime(2026, 12, 3, 7, 51, 9)


def make_project(color=False):
    p = Project(height=11, color=color)
    m = p.messages[0]
    m.enabled = True
    m.speed, m.mode, m.flash = 4, 2, True
    for y in range(11):
        m.bitmap.set(0, y, RED)        # leftmost column of group 0
        m.bitmap.set(9, y, YELLOW)     # second column of group 1
    m2 = p.messages[2]
    m2.enabled = True
    m2.border = True
    m2.mode = 8
    m2.bitmap.set(3, 5, WHITE)
    return p


def test_icons_are_square():
    for name, rows in _PARSED.items():
        assert len(rows) == 12 and all(len(r) == 12 for r in rows), name
    assert len(ICON_KEYS) == len(_PARSED) == 16
    assert len(icon_rows("f", 16)) == 16


def test_usb_header_layout():
    p = make_project()
    p.brightness = 2
    h = protocol.usb_header(p, protocol.ADDRESS_SEND_TO, 1234, NOW)
    assert len(h) == 64
    assert h[:4] == b"wang" and h[4] == 0
    assert h[5] == 0x20                     # brightness index << 4
    assert h[6] == 0b00000001               # flash on message 1
    assert h[7] == 0b00000100               # border on message 3
    assert h[8] == (2 | (3 << 4))           # mode 2, speed 4 -> index 3
    assert h[10] == (8 | (3 << 4))          # laser mode
    assert h[16:18] == b"\x00\x02"          # message 1: 2 groups (width 10 -> 16)
    assert h[18:20] == b"\x00\x00"          # message 2 disabled
    assert h[20:22] == b"\x00\x01"
    assert h[34:37] == bytes([2, 1234 >> 8, 1234 & 0xFF])
    assert h[38:44] == bytes([20, 12, 3, 7, 51, 9])
    assert h[44] == 0


def test_mono_payload_column_major():
    p = make_project()
    data = protocol.bitmap_payload(p)
    assert len(data) == (2 + 1) * 11
    assert data[:11] == bytes([0x80] * 11)      # group 0: column 0 lit
    assert data[11:22] == bytes([0x40] * 11)    # group 1: column 9 -> bit 6
    assert data[22 + 5] == 0x10                 # message 3, row 5, column 3


def test_color_payload_bgr():
    p = make_project(color=True)
    data = protocol.bitmap_payload(p)
    assert len(data) == 3 * 11 * 3
    assert data[0:3] == bytes([0x00, 0x00, 0x80])          # red -> B, G, R
    g1 = 11 * 3
    assert data[g1:g1 + 3] == bytes([0x00, 0x40, 0x40])    # yellow = R + G


def test_reports_padding():
    reps = protocol.usb_reports(b"x" * 130)
    assert [len(r) for r in reps] == [64, 64, 64]
    assert reps[-1][:2] == b"xx" and reps[-1][2:] == bytes(62)


def test_serial_mono_packets():
    p = make_project()
    pk = protocol.serial_mono_packets(p, protocol.ADDRESS_WRITE, 300)
    assert pk[0] == b"hello\x00"
    h = pk[1]
    assert len(h) == 47
    assert h[1] == (3 << 4) | 0x08 | 2                       # speed, flash, mode
    assert h[3] == 0x80 | (3 << 4) and h[42] == 0b100                   # border; mode 8 flagged
    assert h[9] == h[43] == 0x33
    assert h[44:46] == bytes([1, 44])
    assert h[12:14] == b"\x00\x02" and h[18:20] == b"\x00\x02" and h[20:22] == b"\x00\x01"
    assert len(pk) == 2 + 11 + 1 and pk[-1] == b"\x00"
    assert pk[2] == bytes([0x80, 0x40, 0x00])


def test_serial_color_packets_match_usb():
    p = make_project(color=True)
    pk = protocol.serial_color_packets(p, now=NOW)
    assert pk[0] == b"wang" and len(pk[1]) == 60
    assert b"".join(pk) == protocol.usb_stream(p, now=NOW)


def test_group_clamp():
    p = Project(height=11)
    for m in p.messages:
        m.enabled = True
        m.bitmap.set(4095, 0, RED)
    counts = p.group_counts()
    assert sum(counts) == 2560 and counts[:5] == [512] * 5 and counts[5] == 0


def test_project_roundtrip(tmp_path):
    p = make_project(color=True)
    p.messages[0].runs = [["Hi ~0", RED], ["there", YELLOW]]
    f = tmp_path / "x.ledbadge"
    storage.save_project(p, str(f))
    q = storage.load_project(str(f))
    assert q.color and q.messages[0].runs == p.messages[0].runs
    assert q.messages[0].bitmap.px == p.messages[0].bitmap.px
    assert protocol.usb_stream(q, now=NOW) == protocol.usb_stream(p, now=NOW)


def test_bitmap_widths():
    b = Bitmap(11)
    assert b.used_width() == 0 and b.padded_width() == 0
    b.set(12, 3, RED)
    assert b.used_width() == 13 and b.padded_width() == 16


def test_default_project():
    p = default_project()
    assert p.messages[0].enabled and p.messages[0].text == "Hello!"
