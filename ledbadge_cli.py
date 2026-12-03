#!/usr/bin/env python3
# Copyright (C) 2026 LaskaKit
# SPDX-License-Identifier: GPL-3.0-or-later
"""Command-line tool for LED badges. Run with --help for usage.

Copyright (C) 2026 LaskaKit. Licensed under the GNU GPL v3 or later; see LICENSE.
"""

import sys

from ledbadge.cli import main

if __name__ == "__main__":
    sys.exit(main())
