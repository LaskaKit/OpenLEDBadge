#!/usr/bin/env bash
# Copyright (C) 2026 LaskaKit
# SPDX-License-Identifier: GPL-3.0-or-later
# Build a self-contained macOS app: dist/OpenLedBadge.app, plus a .dmg and a .zip of it.
# Run on a Mac (macOS 11 or newer) with Python 3.9+ from python.org or Homebrew.
#
# Environment variables (all optional):
#   TARGET_ARCH         arm64, x86_64 or universal2 (universal2 needs the python.org
#                       "universal2" installer). Default: this Mac's architecture.
#   CODESIGN_IDENTITY   "Developer ID Application: ..." to sign. Default: ad-hoc signature.
#   NOTARY_PROFILE      notarytool keychain profile name, to notarise the .dmg.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' ledbadge/__init__.py)"
PY="${PYTHON:-python3}"
ARCH="${TARGET_ARCH:-$(uname -m)}"
BASENAME="OpenLedBadge-${VERSION}-macos-${ARCH}"
CLI_OUT_NAME="ledbadge-cli-${VERSION}-macos-${ARCH}"

"$PY" -c 'import sys; assert sys.version_info >= (3, 9), "Python 3.9+ needed"'

rm -rf build/venv-macos dist/OpenLedBadge.app dist/OpenLedBadge
"$PY" -m venv build/venv-macos
build/venv-macos/bin/pip install --upgrade pip wheel
build/venv-macos/bin/pip install -r requirements.txt "pyinstaller>=6.10"

TARGET_ARCH="${TARGET_ARCH:-}" CODESIGN_IDENTITY="${CODESIGN_IDENTITY:-}" CLI_OUT_NAME="$CLI_OUT_NAME" \
    build/venv-macos/bin/pyinstaller --noconfirm --clean \
    --distpath dist --workpath build/pyinstaller-macos packaging/openledbadge.spec
rm -rf dist/OpenLedBadge     # intermediate folder; the .app is the deliverable

APP="dist/OpenLedBadge.app"
CLI="dist/$CLI_OUT_NAME"
ENT="packaging/entitlements.plist"
if [ -n "${CODESIGN_IDENTITY:-}" ]; then
    for target in "$APP" "$CLI"; do
        codesign --force --deep --options runtime --timestamp --entitlements "$ENT" \
            -s "$CODESIGN_IDENTITY" "$target"
    done
else
    codesign --force --deep -s - "$APP"
    codesign --force -s - "$CLI"
fi
codesign --verify --deep --strict "$APP"
codesign --verify --strict "$CLI"

rm -f "dist/$BASENAME.zip" "dist/$BASENAME.dmg"

STAGE="$(mktemp -d)"
cp -R "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
# hdiutil sometimes fails with "Resource busy" on CI machines; retry a few times.
for attempt in 1 2 3 4 5; do
    if hdiutil create -volname "Open LED Badge" -srcfolder "$STAGE" -ov -format UDZO "dist/$BASENAME.dmg"; then
        break
    fi
    [ "$attempt" = 5 ] && { echo "hdiutil failed"; exit 1; }
    sleep 10
done
rm -rf "$STAGE"

if [ -n "${CODESIGN_IDENTITY:-}" ]; then
    codesign --force -s "$CODESIGN_IDENTITY" "dist/$BASENAME.dmg"
fi
if [ -n "${NOTARY_PROFILE:-}" ]; then
    xcrun notarytool submit "dist/$BASENAME.dmg" --keychain-profile "$NOTARY_PROFILE" --wait
    xcrun stapler staple "dist/$BASENAME.dmg"
    xcrun stapler staple "$APP"       # the .dmg ticket covers the app inside it
    # Command-line binaries cannot be stapled; notarise them so Gatekeeper finds the ticket online.
    rm -f build/cli-notarize.zip
    ditto -c -k "$CLI" build/cli-notarize.zip
    xcrun notarytool submit build/cli-notarize.zip --keychain-profile "$NOTARY_PROFILE" --wait
fi

ditto -c -k --keepParent "$APP" "dist/$BASENAME.zip"

echo
echo "Built: $APP"
echo "       dist/$BASENAME.dmg"
echo "       dist/$BASENAME.zip"
echo "       dist/$CLI_OUT_NAME (command-line tool)"
if [ -z "${CODESIGN_IDENTITY:-}" ]; then
    echo "Note: ad-hoc signed. Other Macs will ask users to right-click > Open the first time."
fi
