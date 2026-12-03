# Copyright (C) 2026 LaskaKit
# SPDX-License-Identifier: GPL-3.0-or-later
"""Command-line tool for LED badges.

Examples:
    ledbadge-cli list
    ledbadge-cli send "Hello world"
    ledbadge-cli send -m "Jan Novak" --mode still -m "~0 LaskaKit ~0" --mode left --speed 6
    ledbadge-cli send -i logo.png --mode still --brightness 50
    ledbadge-cli send "Hi" --output hi.led          (write a .led file, do not send)
    ledbadge-cli send "Hi" --dry-run                (print the bytes, do not send)
    ledbadge-cli send-file hi.led
    ledbadge-cli send-file my_project.ledbadge

Copyright (C) 2026 LaskaKit. Licensed under the GNU GPL v3 or later.
"""

from __future__ import annotations

import argparse
import os
import sys

from . import __version__
from .core import protocol, storage, transport
from .core.model import BRIGHTNESS_NAMES, MAX_HEIGHT, MESSAGE_COUNT, MIN_HEIGHT, RED, Project

MODES = {
    "left": 0, "right": 1, "up": 2, "down": 3, "still": 4,
    "animation": 5, "drop": 6, "curtain": 7, "laser": 8,
}
COLORS = {"red": 4, "green": 2, "blue": 1, "yellow": 6, "magenta": 5, "cyan": 3, "white": 7}
ADDRESS_MODES = {"none": protocol.ADDRESS_NONE, "write": protocol.ADDRESS_WRITE,
                 "send-to": protocol.ADDRESS_SEND_TO}


# --------------------------------------------------------------------------- argument parsing
class _MessageAction(argparse.Action):
    """-m/-i start a new message; per-message options apply to the latest one."""

    def __call__(self, parser, ns, value, option_string=None):
        items = getattr(ns, "items", None) or []
        if getattr(ns, "defaults", None) is None:
            ns.defaults = {}
        if self.dest == "per_message":
            if not items:
                ns.defaults[self.const] = value
            else:
                items[-1][self.const] = value
        else:
            items.append({"kind": self.dest, "value": value})
        ns.items = items


def _per_message(parser, *flags, key, **kw):
    if kw.get("nargs") != 0:
        kw.setdefault("metavar", key.upper())
    parser.add_argument(*flags, dest="per_message", const=key, action=_MessageAction, **kw)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="ledbadge-cli",
        description="Send text and images to LED name badges (USB 0416:5020 and serial models).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Run 'ledbadge-cli <command> --help' for the options of a command.")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="list connected badges and serial ports")

    s = sub.add_parser(
        "send", help="send text and/or images",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description=(
            "Send up to 8 messages. Each -m (text) or -i (image) starts a new message.\n"
            "Options placed after a message apply to that message only; options placed\n"
            "before the first message are defaults for all messages.\n\n"
            "Icons: ~0 .. ~f in the text insert built-in icons (~0 is a heart). ~~ is a tilde.\n"
            "Modes: " + ", ".join(MODES)))
    s.add_argument("text", nargs="*", help="text of a single message (same as -m TEXT)")
    s.add_argument("-m", "--message", dest="text_msg", action=_MessageAction, metavar="TEXT",
                   help="add a text message")
    s.add_argument("-i", "--image", dest="image_msg", action=_MessageAction, metavar="FILE",
                   help="add a message from a picture (PNG, BMP, GIF, JPG; animated GIFs work)")
    _per_message(s, "--mode", key="mode", choices=list(MODES),
                 help="display mode: " + ", ".join(MODES) + " (default: left)")
    _per_message(s, "--speed", key="speed", type=int, choices=range(1, 9),
                 metavar="1-8", help="speed, 1 (slow) to 8 (fast), default 4")
    _per_message(s, "--flash", key="flash", nargs=0, help="blink the message")
    _per_message(s, "--border", key="border", nargs=0, help="animated border around the message")
    _per_message(s, "--color", key="color", choices=list(COLORS),
                 help="text colour on RGB badges: " + ", ".join(COLORS) + " (default: red)")
    _per_message(s, "--font", key="font", help="system font family for text")
    _per_message(s, "--font-size", key="font_size", type=int, help="font size in pixels")
    _per_message(s, "--bold", key="bold", nargs=0, help="bold text")
    _per_message(s, "--italic", key="italic", nargs=0, help="italic text")
    _per_message(s, "--shift", key="shift", type=int, help="move text down (+) or up (-) by pixels")
    _per_message(s, "--scale", key="scale", nargs=0, help="scale images to the badge height")
    _per_message(s, "--invert", key="invert", nargs=0, help="invert images (dark on light)")

    g = s.add_argument_group("badge")
    g.add_argument("--rows", type=int, default=11, choices=range(MIN_HEIGHT, MAX_HEIGHT + 1),
                   metavar="N", help="badge height in pixels (default 11)")
    g.add_argument("--rgb", action="store_true", help="the badge is a colour (RGB) badge")
    g.add_argument("--brightness", choices=["100", "75", "50", "25"], default="100",
                   help="brightness in percent (default 100)")
    g.add_argument("--fontlib", metavar="DIR",
                   help="folder with the vendor's bitmap fonts (ASC11, HZK16, ...) to use them")
    g.add_argument("--address-mode", choices=list(ADDRESS_MODES), default="none",
                   help="addressable badges: write an address, or send to one address")
    g.add_argument("--address", type=int, default=0, help="badge address 0-9999")
    _add_output_options(s)

    f = sub.add_parser("send-file", help="send a .led file or a .ledbadge project")
    f.add_argument("file")
    _add_output_options(f, allow_output=False)
    return p


def _add_output_options(p, allow_output=True):
    g = p.add_argument_group("output")
    g.add_argument("-d", "--device", help="USB path (/dev/hidrawN) or serial port; default: first USB badge")
    if allow_output:
        g.add_argument("-o", "--output", metavar="FILE.led", help="write a .led file instead of sending")
    g.add_argument("-n", "--dry-run", action="store_true", help="print the bytes instead of sending")
    g.add_argument("-q", "--quiet", action="store_true", help="no progress output")


# --------------------------------------------------------------------------- helpers
def _ensure_qt():
    """Text and image rendering use Qt; run it without a display."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QGuiApplication
    return QGuiApplication.instance() or QGuiApplication(["ledbadge-cli"])


def hexdump(data: bytes, width: int = 16) -> str:
    lines = []
    for i in range(0, len(data), width):
        chunk = data[i:i + width]
        lines.append(f"{i:06x}  " + " ".join(f"{b:02x}" for b in chunk))
    return "\n".join(lines)


def _progress(quiet):
    if quiet:
        return lambda d, t: None

    def show(done, total):
        print(f"\rSending {done}/{total}", end="" if done < total else "\n", file=sys.stderr)
    return show


def build_project(args) -> Project:
    items = list(getattr(args, "items", None) or [])
    if args.text:
        items.insert(0, {"kind": "text_msg", "value": " ".join(args.text)})
    if not items:
        raise SystemExit("Nothing to send: give some text, -m TEXT or -i IMAGE.")
    if len(items) > MESSAGE_COUNT:
        raise SystemExit(f"The badge holds at most {MESSAGE_COUNT} messages.")

    _ensure_qt()
    from .core import render
    from .core.fontlib import FontLibrary

    fontlib = FontLibrary(args.fontlib) if args.fontlib else None
    if args.fontlib and not fontlib.available:
        raise SystemExit(f"No bitmap font files found in {args.fontlib}")

    p = Project(height=args.rows, color=args.rgb,
                brightness=BRIGHTNESS_NAMES.index(args.brightness + "%"),
                address_enabled=args.address_mode != "none", address=args.address)
    for idx, item in enumerate(items):
        opt = dict(getattr(args, "defaults", None) or {})
        opt.update({k: v for k, v in item.items() if k not in ("kind", "value")})
        m = p.messages[idx]
        m.enabled = True
        m.mode = MODES[opt.get("mode", "left")]
        m.speed = opt.get("speed", 4)
        m.flash = "flash" in opt
        m.border = "border" in opt
        color = COLORS[opt.get("color", "red")] if args.rgb else RED
        if item["kind"] == "image_msg":
            m.bitmap = render.load_image(item["value"], p.height, p.color, "scale" in opt,
                                         "invert" in opt, mono_on=RED)
            m.manual_draw = True
        else:
            m.runs = [[item["value"], color]]
            m.font_mode = "bitmap" if fontlib else "system"
            m.font_family = opt.get("font", "")
            m.font_size = opt.get("font_size", p.height)
            m.bold = "bold" in opt
            m.italic = "italic" in opt
            m.v_offset = opt.get("shift", 0)
            m.bitmap = render.render_message(m, p.height, fontlib)
        if m.bitmap.used_width() == 0:
            print(f"Warning: message {idx + 1} is empty.", file=sys.stderr)
    return p


def _deliver(stream: bytes, args, send_fn):
    if getattr(args, "output", None):
        with open(args.output, "wb") as fh:
            fh.write(stream)
        if not args.quiet:
            print(f"Wrote {len(stream)} bytes to {args.output}")
        return 0
    if args.dry_run:
        print(hexdump(stream))
        return 0
    dev = transport.find_device(args.device)
    if not args.quiet:
        print(f"Device: {dev.label}", file=sys.stderr)
    send_fn(dev, _progress(args.quiet))
    if not args.quiet:
        print("Done.", file=sys.stderr)
    return 0


# --------------------------------------------------------------------------- commands
def cmd_list(_args) -> int:
    devices = transport.list_devices()
    if not devices:
        print("No badges or serial ports found.")
        return 1
    for d in devices:
        print(f"{d.kind:6}  {d.path}  {d.label}")
    return 0


def cmd_send(args) -> int:
    p = build_project(args)
    mode = ADDRESS_MODES[args.address_mode]
    stream = protocol.usb_stream(p, mode, args.address)
    return _deliver(stream, args,
                    lambda dev, prog: transport.send(dev, p, mode, args.address, progress=prog))


def cmd_send_file(args) -> int:
    path = args.file
    if path.endswith(storage.PROJECT_SUFFIX):
        p = storage.load_project(path)
        stream = protocol.usb_stream(p)
        return _deliver(stream, args, lambda dev, prog: transport.send(dev, p, progress=prog))
    with open(path, "rb") as fh:
        stream = fh.read()
    return _deliver(stream, args, lambda dev, prog: transport.send_stream(dev, stream, prog))


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return {"list": cmd_list, "send": cmd_send, "send-file": cmd_send_file}[args.command](args)
    except transport.SendError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    except (OSError, ValueError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
