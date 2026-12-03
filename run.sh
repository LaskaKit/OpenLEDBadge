#!/usr/bin/env bash
# Copyright (C) 2026 LaskaKit
# SPDX-License-Identifier: GPL-3.0-or-later
# Create a local virtual environment on first run, then start the app.
set -e
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
    python3 -m venv .venv
    .venv/bin/pip install --upgrade pip
    .venv/bin/pip install -r requirements.txt
fi
exec .venv/bin/python main.py "$@"
