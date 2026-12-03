# Copyright (C) 2026 LaskaKit
# SPDX-License-Identifier: GPL-3.0-or-later
"""Open LED Badge: a cross-platform programmer for 0416:5020 LED name badges.

Copyright (C) 2026 LaskaKit

This program is free software: you can redistribute it and/or modify it under the
terms of the GNU General Public License as published by the Free Software Foundation,
either version 3 of the License, or (at your option) any later version.

This program is distributed in the hope that it will be useful, but WITHOUT ANY
WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A
PARTICULAR PURPOSE. See the GNU General Public License for more details.

The LaskaKit name, the LaskaKit logo and other laskakit.cz trademarks are not
covered by the GPL.
"""

import os
import sys

__version__ = "0.2.0"
APP_NAME = "Open LED Badge"
COMPANY = "LaskaKit"
WEBSITE_URL = "https://www.laskakit.cz"
PRODUCT_URL = "https://www.laskakit.cz/en/bluetooth-led-badge/"


def resource_path(name: str) -> str:
    """Path of a bundled resource, both from source and inside a PyInstaller build."""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return os.path.join(base, "ledbadge", "resources", name)
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "resources", name)
