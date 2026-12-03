#!/usr/bin/env python3
# Copyright (C) 2026 LaskaKit
# SPDX-License-Identifier: GPL-3.0-or-later
"""Start Open LED Badge.

Copyright (C) 2026 LaskaKit. Licensed under the GNU GPL v3 or later; see LICENSE.
"""

import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from ledbadge import APP_NAME, __version__, resource_path
from ledbadge.ui.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setOrganizationName("LaskaKit")
    app.setOrganizationDomain("laskakit.cz")
    app.setDesktopFileName("cz.laskakit.OpenLedBadge")
    app.setWindowIcon(QIcon(resource_path("icon.png")))
    win = MainWindow()
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
