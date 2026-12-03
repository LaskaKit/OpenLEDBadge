# Copyright (C) 2026 LaskaKit
# SPDX-License-Identifier: GPL-3.0-or-later
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

# One QApplication for the whole session, created before any test can make a QGuiApplication.
_app = QApplication.instance() or QApplication([])
