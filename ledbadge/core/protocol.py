# Copyright (C) 2026 LaskaKit
# SPDX-License-Identifier: GPL-3.0-or-later
"""Wire formats understood by the badge firmware.

Three variants exist, chosen by connection and badge type:

* USB HID (VID 0x0416, PID 0x5020) and the ``.led`` export file: a 64-byte
  ``wang`` header followed by bitmap data, written as 64-byte HID reports.
* Serial, colour badges (115200 8N2): the same byte stream as USB.
* Serial, older mono badges (1200 8N1): ``hello`` + brightness, a 47-byte
  header, one packet per pixel row, then a single 0 byte.
"""

from __future__ import annotations

import datetime as _dt

from .model import MESSAGE_COUNT, MAX_WIDTH, Project

ADDRESS_NONE, ADDRESS_WRITE, ADDRESS_SEND_TO = 0, 1, 2
USB_VID, USB_PID = 0x0416, 0x5020
REPORT_SIZE = 64


def _speed_mode_byte(msg) -> int:
    return (msg.mode & 0x0F) | (((msg.speed - 1) & 0x07) << 4)


def _mono_column_bytes(bitmap, group: int, row: int) -> int:
    base = row * MAX_WIDTH + group * 8
    px = bitmap.px
    v = 0
    for i in range(8):
        v = (v << 1) | (1 if px[base + i] else 0)
    return v


def _color_column_bytes(bitmap, group: int, row: int) -> tuple[int, int, int]:
    base = row * MAX_WIDTH + group * 8
    px = bitmap.px
    r = g = b = 0
    for i in range(8):
        c = px[base + i]
        r = (r << 1) | ((c >> 2) & 1)
        g = (g << 1) | ((c >> 1) & 1)
        b = (b << 1) | (c & 1)
    return b, g, r


def usb_header(project: Project, address_mode: int = ADDRESS_NONE, address: int = 0,
               now: _dt.datetime | None = None) -> bytes:
    now = now or _dt.datetime.now()
    msgs = project.messages
    counts = project.group_counts()
    h = bytearray(b"wang")
    h.append(0)
    h.append((project.brightness << 4) & 0xF0)
    flash = border = 0
    for i in range(MESSAGE_COUNT):
        if msgs[i].flash:
            flash |= 1 << i
        if msgs[i].border:
            border |= 1 << i
    h += bytes([flash, border])
    h += bytes(_speed_mode_byte(m) for m in msgs)
    for n in counts:
        h += bytes([(n >> 8) & 0xFF, n & 0xFF])
    h += b"\x00\x00"
    if address_mode in (ADDRESS_WRITE, ADDRESS_SEND_TO):
        h += bytes([address_mode, (address >> 8) & 0xFF, address & 0xFF])
    else:
        h += b"\x00\x00\x00"
    h.append(0)
    # The vendor tool sends year // 100 here (i.e. 20); kept for firmware compatibility.
    h += bytes([now.year // 100, now.month, now.day, now.hour, now.minute, now.second])
    h.append(project.security_code & 0xFF)
    h += bytes(REPORT_SIZE - len(h))
    return bytes(h)


def bitmap_payload(project: Project) -> bytes:
    """Column-major data: for each message, each 8-column group, each row."""
    out = bytearray()
    counts = project.group_counts()
    for msg, n in zip(project.messages, counts):
        bm = msg.bitmap
        for g in range(n):
            for row in range(project.height):
                if project.color:
                    out += bytes(_color_column_bytes(bm, g, row))
                else:
                    out.append(_mono_column_bytes(bm, g, row))
    return bytes(out)


def usb_stream(project: Project, address_mode: int = ADDRESS_NONE, address: int = 0,
               now: _dt.datetime | None = None) -> bytes:
    """Full byte stream for USB HID, colour serial and the .led export file."""
    return usb_header(project, address_mode, address, now) + bitmap_payload(project)


def usb_reports(stream: bytes) -> list[bytes]:
    """Split into 64-byte reports, zero-padding the last one."""
    reports = []
    for i in range(0, len(stream), REPORT_SIZE):
        chunk = stream[i:i + REPORT_SIZE]
        reports.append(chunk + bytes(REPORT_SIZE - len(chunk)))
    return reports


def serial_color_packets(project: Project, address_mode: int = ADDRESS_NONE, address: int = 0,
                         now: _dt.datetime | None = None) -> list[bytes]:
    """Colour badges over a serial port: 'wang', the remaining 60 header bytes, then 64-byte chunks."""
    stream = usb_stream(project, address_mode, address, now)
    packets = [stream[:4], stream[4:64]]
    for i in range(64, len(stream), 64):
        packets.append(stream[i:i + 64])
    return packets


_SERIAL_ADDRESS_FLAG = {ADDRESS_NONE: 0x55, ADDRESS_WRITE: 0x33, ADDRESS_SEND_TO: 0xAA}


def serial_mono_packets(project: Project, address_mode: int = ADDRESS_NONE,
                        address: int = 0) -> list[bytes]:
    """Older monochrome badges over a serial port (1200 baud)."""
    msgs = project.messages
    counts = project.group_counts()
    packets = [b"hello" + bytes([project.brightness & 0xFF])]
    h = bytearray(47)
    offset = 0
    for i, m in enumerate(msgs):
        b = ((m.speed - 1) & 0x07) << 4
        if m.flash:
            b |= 0x08
        if m.border:
            b |= 0x80
        if m.mode < 8:
            b |= m.mode
        else:
            h[42] |= 1 << i
        h[i + 1] = b
        n = counts[i]
        h[(i << 2) + 10] = (offset >> 8) & 0xFF
        h[(i << 2) + 11] = offset & 0xFF
        h[(i << 2) + 12] = (n >> 8) & 0xFF
        h[(i << 2) + 13] = n & 0xFF
        offset += n
    flag = _SERIAL_ADDRESS_FLAG.get(address_mode, 0x55)
    h[9] = flag
    h[43] = flag
    if address_mode != ADDRESS_NONE:
        h[44] = (address >> 8) & 0xFF
        h[45] = address & 0xFF
    packets.append(bytes(h))
    for row in range(project.height):
        rowbytes = bytearray()
        for m, n in zip(msgs, counts):
            for g in range(n):
                rowbytes.append(_mono_column_bytes(m.bitmap, g, row))
        packets.append(bytes(rowbytes))
    packets.append(b"\x00")
    return packets
