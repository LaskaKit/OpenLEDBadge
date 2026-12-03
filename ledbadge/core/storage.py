# Copyright (C) 2026 LaskaKit
# SPDX-License-Identifier: GPL-3.0-or-later
"""Project files (.ledbadge, JSON) and the .led export."""

from __future__ import annotations

import json
from dataclasses import asdict, fields

from . import protocol
from .model import Bitmap, Message, Project

FORMAT = "open-led-badge"
VERSION = 1
PROJECT_SUFFIX = ".ledbadge"


def project_to_dict(p: Project) -> dict:
    d = {"format": FORMAT, "version": VERSION}
    for f in fields(Project):
        if f.name != "messages":
            d[f.name] = getattr(p, f.name)
    msgs = []
    for m in p.messages:
        md = {f.name: getattr(m, f.name) for f in fields(Message) if f.name != "bitmap"}
        md["bitmap"] = m.bitmap.to_rows()
        msgs.append(md)
    d["messages"] = msgs
    return d


def project_from_dict(d: dict) -> Project:
    if d.get("format") != FORMAT:
        raise ValueError("Not an Open LED Badge project file.")
    kw = {f.name: d[f.name] for f in fields(Project) if f.name != "messages" and f.name in d}
    height = int(kw.get("height", 11))
    msgs = []
    for md in d.get("messages", [])[:8]:
        mk = {f.name: md[f.name] for f in fields(Message) if f.name != "bitmap" and f.name in md}
        m = Message(**mk)
        m.runs = [[str(t), int(c)] for t, c in m.runs]
        m.bitmap = Bitmap.from_rows(height, md.get("bitmap", []))
        msgs.append(m)
    return Project(messages=msgs, **kw)


def save_project(p: Project, path: str) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(project_to_dict(p), fh, ensure_ascii=False, indent=1)


def load_project(path: str) -> Project:
    with open(path, encoding="utf-8") as fh:
        return project_from_dict(json.load(fh))


def export_led(p: Project, path: str, address_mode: int = protocol.ADDRESS_NONE,
               address: int = 0) -> int:
    data = protocol.usb_stream(p, address_mode, address)
    with open(path, "wb") as fh:
        fh.write(data)
    return len(data)


__all__ = ["save_project", "load_project", "export_led", "PROJECT_SUFFIX", "asdict"]
