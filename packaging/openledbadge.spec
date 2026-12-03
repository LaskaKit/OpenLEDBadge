# -*- mode: python ; coding: utf-8 -*-
# Copyright (C) 2026 LaskaKit
# SPDX-License-Identifier: GPL-3.0-or-later
# PyInstaller spec shared by build_linux.sh, build_macos.sh and build_windows.ps1.
#
# Linux and Windows: one self-contained executable file.
# macOS: one self-contained OpenLedBadge.app bundle (macOS apps are folders by design;
#        the build script also wraps it in a .dmg and a .zip).

import os
import re
import sys

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
RES = os.path.join(ROOT, "ledbadge", "resources")

with open(os.path.join(ROOT, "ledbadge", "__init__.py"), encoding="utf-8") as fh:
    VERSION = re.search(r'__version__ = "([^"]+)"', fh.read()).group(1)

NAME = "OpenLedBadge"
IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
TARGET_ARCH = os.environ.get("TARGET_ARCH") or None      # macOS: x86_64, arm64 or universal2
OUT_NAME = os.environ.get("OUT_NAME", NAME)

hiddenimports = ["serial", "serial.tools.list_ports"]
if not sys.platform.startswith("linux"):
    hiddenimports.append("hid")      # Linux uses /dev/hidraw directly

# Qt modules the app does not use; keeps the binary smaller.
excludes = [
    "tkinter", "unittest", "pydoc", "pytest",
    "PySide6.QtNetwork", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtQuickWidgets",
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebChannel",
    "PySide6.QtMultimedia", "PySide6.QtMultimediaWidgets", "PySide6.QtPdf",
    "PySide6.QtSql", "PySide6.QtTest", "PySide6.QtOpenGL", "PySide6.QtOpenGLWidgets",
    "PySide6.Qt3DCore", "PySide6.QtCharts", "PySide6.QtDataVisualization",
    "PySide6.QtBluetooth", "PySide6.QtPositioning", "PySide6.QtSensors",
]

a = Analysis(
    [os.path.join(ROOT, "main.py")],
    pathex=[ROOT],
    binaries=[],
    datas=[(RES, "ledbadge/resources")],
    hiddenimports=hiddenimports,
    excludes=excludes,
    noarchive=False,
    optimize=1,
)
pyz = PYZ(a.pure)

version_info = None
if IS_WIN:
    from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct,
                                                     StringTable, VarFileInfo, VarStruct,
                                                     VSVersionInfo)
    nums = tuple(int(x) for x in (VERSION.split(".") + ["0", "0", "0"])[:4])
    version_info = VSVersionInfo(
        ffi=FixedFileInfo(filevers=nums, prodvers=nums),
        kids=[
            StringFileInfo([StringTable("040904B0", [
                StringStruct("CompanyName", "LaskaKit"),
                StringStruct("FileDescription", "Open LED Badge"),
                StringStruct("FileVersion", VERSION),
                StringStruct("InternalName", NAME),
                StringStruct("LegalCopyright", "Copyright (C) 2026 LaskaKit. GNU GPL v3 or later."),
                StringStruct("OriginalFilename", OUT_NAME + ".exe"),
                StringStruct("ProductName", "Open LED Badge"),
                StringStruct("ProductVersion", VERSION),
            ])]),
            VarFileInfo([VarStruct("Translation", [0x0409, 1200])]),
        ],
    )

if IS_MAC:
    exe = EXE(
        pyz, a.scripts, [],
        exclude_binaries=True,
        name=NAME,
        console=False,
        strip=False,
        upx=False,
        target_arch=TARGET_ARCH,
        codesign_identity=os.environ.get("CODESIGN_IDENTITY") or None,
        entitlements_file=None,
    )
    coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name=NAME)
    app = BUNDLE(
        coll,
        name=NAME + ".app",
        icon=os.path.join(RES, "icon.icns"),
        bundle_identifier="cz.laskakit.OpenLedBadge",
        version=VERSION,
        info_plist={
            "CFBundleDisplayName": "Open LED Badge",
            "CFBundleName": "Open LED Badge",
            "CFBundleShortVersionString": VERSION,
            "NSHighResolutionCapable": True,
            "NSHumanReadableCopyright": "Copyright (C) 2026 LaskaKit. GNU GPL v3 or later.",
            "LSMinimumSystemVersion": "11.0",
        },
    )
else:
    exe = EXE(
        pyz, a.scripts, a.binaries, a.datas, [],
        name=OUT_NAME,
        console=False,
        strip=False,
        upx=False,                 # UPX corrupts Qt libraries and upsets antivirus scanners
        runtime_tmpdir=None,
        icon=os.path.join(RES, "icon.ico") if IS_WIN else None,
        version=version_info,
    )

# ---------------------------------------------------------------------------- command-line tool
# A second single-file executable, ledbadge-cli, for scripting and for customers who
# build their own tools. It renders text with Qt but needs no display.
CLI_NAME = os.environ.get("CLI_OUT_NAME", "ledbadge-cli")
cli_a = Analysis(
    [os.path.join(ROOT, "ledbadge_cli.py")],
    pathex=[ROOT],
    binaries=[],
    datas=[(RES, "ledbadge/resources")],
    hiddenimports=hiddenimports,
    excludes=excludes + ["PySide6.QtWidgets"],
    noarchive=False,
    optimize=1,
)
cli_pyz = PYZ(cli_a.pure)
cli_exe = EXE(
    cli_pyz, cli_a.scripts, cli_a.binaries, cli_a.datas, [],
    name=CLI_NAME,
    console=True,
    strip=False,
    upx=False,
    target_arch=TARGET_ARCH if IS_MAC else None,
    codesign_identity=(os.environ.get("CODESIGN_IDENTITY") or None) if IS_MAC else None,
    icon=os.path.join(RES, "icon.ico") if IS_WIN else None,
    version=version_info,
)
