# Copyright (C) 2026 LaskaKit
# SPDX-License-Identifier: GPL-3.0-or-later
# Build a single portable Windows executable: dist\OpenLedBadge-<version>-windows-x64.exe
# Runs on Windows 10 and 11. Needs Python 3.9+ (64-bit) from python.org or the Microsoft Store.
#
# Usage (PowerShell):
#   powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1
# Optional: $env:PYTHON = path of python.exe to use (default: the py launcher).
# Optional: $env:SIGN_CERT_THUMBPRINT = "<thumbprint>" to sign with signtool.

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$Version = (Select-String -Path "ledbadge\__init__.py" -Pattern '__version__ = "(.+)"').Matches[0].Groups[1].Value
$OutName = "OpenLedBadge-$Version-windows-x64"
$CliOutName = "ledbadge-cli-$Version-windows-x64"

# Find Python: prefer the py launcher, then python.exe.
if ($env:PYTHON) { $PyExe = $env:PYTHON; $PyArgs = @() }
elseif (Get-Command py -ErrorAction SilentlyContinue) { $PyExe = "py"; $PyArgs = @("-3") }
elseif (Get-Command python -ErrorAction SilentlyContinue) { $PyExe = "python"; $PyArgs = @() }
else { throw "Python 3 was not found. Install it from https://www.python.org/downloads/windows/" }

& $PyExe @PyArgs -c "import sys, struct; assert sys.version_info >= (3, 9), 'Python 3.9+ needed'; assert struct.calcsize('P') == 8, '64-bit Python needed'"
if ($LASTEXITCODE -ne 0) { throw "Unsuitable Python" }

$Venv = "build\venv-windows"
if (Test-Path $Venv) { Remove-Item -Recurse -Force $Venv }
& $PyExe @PyArgs -m venv $Venv
$VPy = Join-Path $Venv "Scripts\python.exe"
& $VPy -m pip install --upgrade pip wheel
& $VPy -m pip install -r requirements.txt "pyinstaller>=6.10"
if ($LASTEXITCODE -ne 0) { throw "pip install failed" }

$env:OUT_NAME = $OutName
$env:CLI_OUT_NAME = $CliOutName
& $VPy -m PyInstaller --noconfirm --clean --distpath dist --workpath build\pyinstaller-windows packaging\openledbadge.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

$Exe = "dist\$OutName.exe"
$CliExe = "dist\$CliOutName.exe"
if ($env:SIGN_CERT_THUMBPRINT) {
    signtool sign /sha1 $env:SIGN_CERT_THUMBPRINT /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 $Exe $CliExe
}

Write-Host ""
Write-Host "Built: $Exe"
Write-Host "       $CliExe (command-line tool)"
