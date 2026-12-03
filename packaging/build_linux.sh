#!/usr/bin/env bash
# Copyright (C) 2026 LaskaKit
# SPDX-License-Identifier: GPL-3.0-or-later
# Build a single portable Linux executable (X11 and Wayland): dist/OpenLedBadge-<version>-linux-<arch>
#
# Usage:
#   packaging/build_linux.sh              build in a Debian 12 container (podman or docker) so the
#                                         result runs on any distro with glibc 2.36 or newer
#                                         (Debian 12+, Ubuntu 24.04+, Fedora 37+, ...)
#   packaging/build_linux.sh --native     build with this machine's Python (the result needs a
#                                         glibc at least as new as this machine's)
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' ledbadge/__init__.py)"
ARCH="$(uname -m)"
OUT_NAME="OpenLedBadge-${VERSION}-linux-${ARCH}"
CLI_OUT_NAME="ledbadge-cli-${VERSION}-linux-${ARCH}"
# Override with BUILD_IMAGE=... (any Debian/Ubuntu image with python3 and venv). An older
# glibc widens compatibility but makes pip fall back to older PySide6 releases.
IMAGE="${BUILD_IMAGE:-python:3.12-slim-bookworm}"

# Qt's X11 and Wayland plugins need these at build time so PyInstaller bundles them
# (libxcb-cursor0 in particular is missing on many systems).
DEB_PACKAGES="binutils libgl1 libegl1 libglib2.0-0 libfontconfig1 libfreetype6 libdbus-1-3 \
  libxkbcommon0 libxkbcommon-x11-0 libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 \
  libxcb-randr0 libxcb-render-util0 libxcb-shape0 libxcb-xinerama0 libxcb-xkb1 libxcb-xfixes0 \
  libxcb-shm0 libxcb-sync1 libxcb-render0 libx11-xcb1 libwayland-client0 libwayland-cursor0 \
  libwayland-egl1"
FEDORA_PACKAGES="binutils python3 mesa-libGL mesa-libEGL fontconfig freetype dbus-libs \
  libxkbcommon libxkbcommon-x11 xcb-util-cursor xcb-util-wm xcb-util-image xcb-util-keysyms \
  xcb-util-renderutil libwayland-client libwayland-cursor libwayland-egl"

build_native() {
    local py="${PYTHON:-python3}"
    "$py" -c 'import sys; assert sys.version_info >= (3, 9), "Python 3.9+ needed"'
    if ! ldconfig -p 2>/dev/null | grep -q libxcb-cursor.so.0; then
        echo "WARNING: libxcb-cursor is not installed, so it cannot be bundled."
        echo "         Fedora/Ultramarine: sudo dnf install $FEDORA_PACKAGES"
        echo "         Debian/Ubuntu:      sudo apt install $DEB_PACKAGES"
    fi
    rm -rf build/venv-linux
    "$py" -m venv build/venv-linux
    build/venv-linux/bin/pip install --upgrade pip wheel
    build/venv-linux/bin/pip install -r requirements.txt "pyinstaller>=6.10"
    OUT_NAME="$OUT_NAME" CLI_OUT_NAME="$CLI_OUT_NAME" build/venv-linux/bin/pyinstaller --noconfirm --clean \
        --distpath dist --workpath build/pyinstaller-linux packaging/openledbadge.spec
    chmod +x "dist/$OUT_NAME" "dist/$CLI_OUT_NAME"
    echo
    echo "Built: dist/$OUT_NAME"
    echo "       dist/$CLI_OUT_NAME (command-line tool)"
    echo "glibc needed: $(ldd --version | head -1 | awk '{print $NF}') or newer"
}

build_container() {
    local engine
    if command -v podman >/dev/null; then engine=podman
    elif command -v docker >/dev/null; then engine=docker
    else
        echo "Neither podman nor docker was found. Install one (Fedora: sudo dnf install podman)"
        echo "or run with --native."
        exit 1
    fi
    echo "Building in $IMAGE with $engine..."
    "$engine" run --rm -v "$ROOT":/src:Z -w /src "$IMAGE" bash -c "
        set -e
        apt-get update -qq
        DEBIAN_FRONTEND=noninteractive apt-get install -y -qq $DEB_PACKAGES >/dev/null
        packaging/build_linux.sh --native
        chown -R $(id -u):$(id -g) dist build
    "
}

case "${1:-}" in
    --native) build_native ;;
    ""|--container) build_container ;;
    *) echo "Usage: $0 [--native|--container]"; exit 2 ;;
esac
