# Copyright (C) 2026 LaskaKit
# SPDX-License-Identifier: GPL-3.0-or-later
"""Finding badges and sending data to them over USB HID or a serial port."""

from __future__ import annotations

import glob
import os
import sys
import time
from dataclasses import dataclass

from . import protocol

try:
    import hid  # "hidapi" package (cython-hidapi)
except Exception:  # pragma: no cover - optional dependency
    hid = None

try:
    import serial
    import serial.tools.list_ports
except Exception:  # pragma: no cover - optional dependency
    serial = None


@dataclass
class Device:
    kind: str      # "usb" or "serial"
    path: str      # hidapi path, /dev/hidrawN or serial port name
    label: str

    def key(self) -> str:
        return f"{self.kind}:{self.path}"


class SendError(Exception):
    pass


def _linux_hidraw_devices() -> list[str]:
    found = []
    for node in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        try:
            with open(os.path.join(node, "device", "uevent")) as fh:
                uevent = fh.read().upper()
        except OSError:
            continue
        if "HID_ID=0003:00000416:00005020" in uevent:
            found.append("/dev/" + os.path.basename(node))
    return found


def list_devices() -> list[Device]:
    devices: list[Device] = []
    seen = set()
    if sys.platform.startswith("linux"):
        # Talk to the kernel's hidraw nodes directly: no native library needed.
        for i, p in enumerate(_linux_hidraw_devices()):
            devices.append(Device("usb", p, f"USB badge {i + 1} ({os.path.basename(p)})"))
    if not devices and hid is not None:
        try:
            for i, info in enumerate(hid.enumerate(protocol.USB_VID, protocol.USB_PID)):
                path = info["path"]
                path_s = path.decode(errors="replace") if isinstance(path, bytes) else str(path)
                if path_s in seen:
                    continue
                seen.add(path_s)
                devices.append(Device("usb", path_s, f"USB badge {len(devices) + 1}"))
        except Exception:
            pass
    if serial is not None:
        try:
            for port in serial.tools.list_ports.comports():
                desc = port.description if port.description and port.description != "n/a" else ""
                label = f"Serial {port.device}" + (f" ({desc})" if desc else "")
                devices.append(Device("serial", port.device, label))
        except Exception:
            pass
    return devices


def _write_hid(path: str, reports: list[bytes], progress) -> None:
    if path.startswith("/dev/hidraw"):
        try:
            fd = os.open(path, os.O_WRONLY)
        except PermissionError as e:
            raise SendError(
                f"No permission to open {path}. Install the udev rule from the README "
                "(or run once with sudo to confirm the badge works).") from e
        except OSError as e:
            raise SendError(f"Could not open {path}: {e}") from e
        try:
            for i, rep in enumerate(reports):
                os.write(fd, b"\x00" + rep)
                progress(i + 1, len(reports))
        finally:
            os.close(fd)
        return
    if hid is None:
        raise SendError("The 'hidapi' Python package is not installed.")
    dev = hid.device()
    try:
        dev.open_path(path.encode() if isinstance(path, str) else path)
    except Exception as e:
        raise SendError(
            f"Could not open the USB badge ({e}). On Linux this is usually a permissions "
            "problem: install the udev rule from the README.") from e
    try:
        for i, rep in enumerate(reports):
            n = dev.write(b"\x00" + rep)
            if n < 0:
                raise SendError("Write to the USB badge failed.")
            progress(i + 1, len(reports))
    finally:
        dev.close()


def _write_serial(port: str, packets: list[bytes], baud: int, stopbits: int,
                  gap_s: float, header_pause_s: float, progress) -> None:
    if serial is None:
        raise SendError("The 'pyserial' Python package is not installed.")
    sb = serial.STOPBITS_TWO if stopbits == 2 else serial.STOPBITS_ONE
    try:
        with serial.Serial(port, baudrate=baud, bytesize=8, parity="N", stopbits=sb,
                           timeout=2, write_timeout=10) as s:
            s.dtr = True
            for i, pkt in enumerate(packets):
                time.sleep(gap_s)
                s.write(pkt)
                s.flush()
                if i == 1:
                    time.sleep(header_pause_s)
                progress(i + 1, len(packets))
    except serial.SerialException as e:
        raise SendError(f"Serial port error: {e}") from e


def find_device(path: str | None = None) -> Device:
    """The device with this path (USB path or serial port), or the first USB badge."""
    if path:
        for d in list_devices():
            if d.path == path:
                return d
        if path.startswith("/dev/hidraw"):
            return Device("usb", path, path)
        return Device("serial", path, path)
    for d in list_devices():
        if d.kind == "usb":
            return d
    raise SendError("No USB badge found. Plug it in, or give a device with --device.")


def send_stream(device: Device, stream: bytes, progress=lambda done, total: None) -> None:
    """Send a ready-made USB stream (for example the contents of a .led file)."""
    if not stream.startswith(b"wang"):
        raise SendError("Not a badge data stream (it must start with 'wang').")
    if device.kind == "usb":
        _write_hid(device.path, protocol.usb_reports(stream), progress)
    else:
        packets = [stream[:4], stream[4:64]] + [stream[i:i + 64] for i in range(64, len(stream), 64)]
        _write_serial(device.path, packets, 115200, 2, 0.010, 1.4, progress)


def send(device: Device, project, address_mode: int = protocol.ADDRESS_NONE,
         address: int = 0, progress=lambda done, total: None) -> None:
    if device.kind == "usb":
        stream = protocol.usb_stream(project, address_mode, address)
        _write_hid(device.path, protocol.usb_reports(stream), progress)
    elif project.color:
        packets = protocol.serial_color_packets(project, address_mode, address)
        _write_serial(device.path, packets, 115200, 2, 0.010, 1.4, progress)
    else:
        packets = protocol.serial_mono_packets(project, address_mode, address)
        _write_serial(device.path, packets, 1200, 1, 0.030, 1.0, progress)
