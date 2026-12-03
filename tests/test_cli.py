# Copyright (C) 2026 LaskaKit
# SPDX-License-Identifier: GPL-3.0-or-later
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QColor, QImage

from ledbadge import cli
from ledbadge.core import storage


def run(tmp_path, *args):
    out = tmp_path / "out.led"
    assert cli.main(list(args) + ["-o", str(out), "-q"]) == 0
    return out.read_bytes()


def test_single_text_defaults(tmp_path):
    d = run(tmp_path, "send", "Hello")
    assert d[:4] == b"wang" and d[5] == 0
    assert d[8] == (0 | 3 << 4)                       # scroll left, speed 4
    groups = int.from_bytes(d[16:18], "big")
    assert groups > 0 and len(d) == 64 + groups * 11


def test_per_message_options(tmp_path):
    d = run(tmp_path, "send", "--speed", "2", "-m", "A", "--mode", "still", "--flash",
            "-m", "B", "--mode", "laser", "--speed", "8", "--border", "--brightness", "25")
    assert d[5] == 3 << 4
    assert d[6] == 0b01 and d[7] == 0b10
    assert d[8] == 4 | (1 << 4)
    assert d[9] == 8 | (7 << 4)


def test_rgb_and_rows(tmp_path):
    d = run(tmp_path, "send", "--rows", "16", "--rgb", "-m", "Hi", "--color", "green")
    groups = int.from_bytes(d[16:18], "big")
    payload = d[64:]
    assert len(payload) == groups * 16 * 3
    assert any(payload[1::3]) and not any(payload[0::3]) and not any(payload[2::3])   # only G


def test_image_message(tmp_path):
    img = QImage(10, 11, QImage.Format_RGB32)
    img.fill(QColor(255, 255, 255))
    path = tmp_path / "a.png"
    img.save(str(path))
    d = run(tmp_path, "send", "-i", str(path), "--mode", "still")
    assert int.from_bytes(d[16:18], "big") == 2
    assert d[64:64 + 11] == b"\xff" * 11 and d[75:86] == b"\xc0" * 11


def test_send_file_dry_run(tmp_path, capsys):
    led = tmp_path / "x.led"
    led.write_bytes(run(tmp_path, "send", "X"))
    assert cli.main(["send-file", str(led), "--dry-run"]) == 0
    assert capsys.readouterr().out.startswith("000000  77 61 6e 67")


def test_project_file(tmp_path, capsys):
    from ledbadge.core.model import default_project
    p = default_project()
    p.messages[0].bitmap.set(0, 0, 4)
    f = tmp_path / "p.ledbadge"
    storage.save_project(p, str(f))
    assert cli.main(["send-file", str(f), "-n"]) == 0
    assert "77 61 6e 67" in capsys.readouterr().out


def test_too_many_messages(tmp_path):
    args = ["send"] + sum((["-m", str(i)] for i in range(9)), []) + ["-n"]
    with pytest.raises(SystemExit):
        cli.main(args)


def test_no_device_error(monkeypatch, capsys):
    monkeypatch.setattr(cli.transport, "list_devices", lambda: [])
    assert cli.main(["send", "Hi", "-q"]) == 1
    assert "No USB badge" in capsys.readouterr().err
