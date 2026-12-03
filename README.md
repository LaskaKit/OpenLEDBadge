# Open LED Badge

By [LaskaKit](https://www.laskakit.cz). Made for the
[LaskaKit LED badge](https://www.laskakit.cz/en/bluetooth-led-badge/) (11 x 46, single colour),
and works with other badges of the same family.

A cross-platform replacement for the Windows-only "LED Display Profession Program"
(`BmpBadge.exe`) used to program LED name badges. Written in Python with PySide6 (Qt 6).

Supported badges:

* USB badges with ID `0416:5020` (single colour and RGB, 11, 12 or 16 rows, or any
  height from 7 to 16 rows).
* Older serial badges, single colour (1200 baud) and colour (115200 baud).

## Portable builds

Each script makes one self-contained file with Python, Qt and every library inside, plus a
second one for the command-line tool (`ledbadge-cli-<version>-<system>`).
Run it on the system you are building for:

| System                          | Command                                                            | Result                                          |
|---------------------------------|--------------------------------------------------------------------|-------------------------------------------------|
| Linux (X11 and Wayland)         | `packaging/build_linux.sh`                                         | `dist/OpenLedBadge-<version>-linux-x86_64`      |
| macOS 11+                       | `packaging/build_macos.sh`                                         | `dist/OpenLedBadge.app`, plus `.dmg` and `.zip` |
| Windows 10 and 11               | `powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1` | `dist\OpenLedBadge-<version>-windows-x64.exe`   |

Notes:

* **Linux**: by default the build runs in a Debian 12 container (podman or docker), so the
  binary works on any distribution with glibc 2.36 or newer (Debian 12+, Ubuntu 24.04+,
  Fedora 37+ and so on). Set `BUILD_IMAGE` to use another Debian-based image. `--native` builds with the
  local Python instead; the binary then needs a glibc at least as new as the build machine's.
  The binary contains the X11 (`xcb`) and Wayland platform plugins and the X libraries that
  many systems lack (such as `libxcb-cursor`). Qt picks Wayland or X11 on its own; set
  `QT_QPA_PLATFORM=xcb` or `wayland` to force one. USB access still needs the udev rule below.
* **macOS**: a macOS app is a folder by design, so the single deliverable is the `.app`
  (shipped inside the `.dmg`). Without `CODESIGN_IDENTITY` it is ad-hoc signed, and users must
  right-click > Open the first time. Set `CODESIGN_IDENTITY` and `NOTARY_PROFILE` for a signed,
  notarised release. `TARGET_ARCH=universal2` makes one build for Intel and Apple silicon
  (needs the python.org universal2 Python).
* **Windows**: set `SIGN_CERT_THUMBPRINT` to sign the `.exe`. Unsigned single-file builds
  can trigger SmartScreen warnings.
* Single-file builds unpack to a temporary folder at start, so they take a second or two to open.
* The portable `userdata` folder is created next to the executable (Linux, Windows). On macOS
  settings go to `~/Library/Application Support`.

## GitHub Actions

* **Build** (`.github/workflows/build.yml`) runs on every push and pull request: the tests,
  then the Linux (x86_64 and ARM64), macOS (Apple silicon) and Windows builds. The files are
  attached to the workflow run as artifacts.
* **Release** (`.github/workflows/release.yml`) publishes a GitHub release. To release:

  ```bash
  # 1. set __version__ = "0.3.0" in ledbadge/__init__.py and commit
  git tag v0.3.0
  git push origin v0.3.0
  ```

  The tag must match `__version__`, or the release stops. It builds everything, adds
  `SHA256SUMS.txt`, and creates the release with download notes. A tag with a hyphen
  (`v0.3.0-rc1`) makes a pre-release. To rebuild an existing tag, run the workflow by hand
  from the Actions tab.

Optional repository secrets for signed and notarised macOS builds (without them the macOS
build is ad-hoc signed):

| Secret                       | Content                                                         |
|------------------------------|-----------------------------------------------------------------|
| `MACOS_CERTIFICATE_P12`      | "Developer ID Application" certificate and key, `.p12`, base64  |
| `MACOS_CERTIFICATE_PASSWORD` | password of the `.p12`                                          |
| `MACOS_SIGNING_IDENTITY`     | e.g. `Developer ID Application: LaskaKit s.r.o. (TEAMID)`       |
| `APPLE_ID`                   | Apple ID used for notarisation                                  |
| `APPLE_TEAM_ID`              | Apple developer team ID                                         |
| `APPLE_APP_PASSWORD`         | app-specific password for that Apple ID                         |

The ARM64 Linux job uses GitHub's `ubuntu-24.04-arm` runners, which are free for public
repositories. Remove that matrix entry in `build.yml` if the repository is private.

## Running from source (Fedora / Ultramarine)

```bash
./run.sh
```

The first run creates `.venv` and installs the dependencies from `requirements.txt`.
To do it by hand:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python main.py
```

### USB permissions (Linux)

Without this, sending fails with a permission error:

```bash
sudo cp 99-led-badge.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules
sudo udevadm trigger
```

Then unplug the badge and plug it back in. For serial badges, add yourself to the
`dialout` group (`sudo usermod -aG dialout $USER`) and log out and back in.

### Optional: the badge's own pixel fonts

By default text is drawn with your system fonts. The original software also had pixel fonts
for ASCII, Chinese, Japanese and Korean (and rotated CJK glyphs). They are not included here,
but the app can read them from your copy of the original installer:

```bash
sudo dnf install msitools
msiextract -C ~/badge-original "BMPBadgeSetup.msi"
```

Then open **Badge > Settings** and pick `~/badge-original/fontlib` (or put a `fontlib`
folder next to `main.py` and it is found on its own).

## Portable data

Settings and the last session are stored in a `userdata` folder next to the app when that
folder is writable, so the whole app folder can be moved around. Otherwise the app uses
the normal per-user data folder. The session is saved on exit and reloaded at start,
as the original did.

## Features compared to the original

| Original                                                         | Here                                                     |
|------------------------------------------------------------------|----------------------------------------------------------|
| 8 messages, each ticked to send                                  | Same                                                     |
| Per message: speed 1-8, 9 display modes, flash, border ("lamp")  | Same                                                     |
| Global brightness 100/75/50/25%                                  | Same                                                     |
| Text with system fonts (font, size, bold, italic, up/down shift) | Same                                                     |
| "Auto" pixel fonts for ASCII/CJK, "Fall" rotated CJK             | Same, when the font folder is set (see above)            |
| Per-character colours on RGB badges (7 colours)                  | Same                                                     |
| 16 insertable icons (`~0`..`~f`)                                 | 16 icons, new designs                                    |
| Pixel editing (left draws, right erases)                         | Same, plus zoom and line drawing while dragging          |
| Load BMP/JPG/GIF/ICO, animated GIF as 48-column frames           | Same, plus PNG/WebP, scale-to-height and invert options  |
| Save message as picture                                          | PNG or BMP                                               |
| Preview of the scroll/animation                                  | Approximate preview of all modes                         |
| Badge type 11/12/16 rows, mono or RGB, custom rows               | Same                                                     |
| Preview width, grid, round/square dots                           | Same                                                     |
| Address: write address, send to address, ignore address          | Same (enable in Settings)                                |
| Export `.led` file                                               | Same bytes as sent over USB                              |
| USB HID and serial sending                                       | Same                                                     |
| New/Open/Save/Save As (`.tls`)                                   | Same, as `.ledbadge` (JSON). Old `.tls` files are not read |
| Skins, 8 interface languages, Word help files                    | Not included; English interface                          |
| Licence check-in to a local TCP service                          | Not included; its "security code" can be set in Settings |

## Command-line tool

`ledbadge_cli.py` (packaged as `ledbadge-cli`) sends to the badge without the GUI, for
scripts and automation:

```bash
python3 ledbadge_cli.py list                                   # connected badges
python3 ledbadge_cli.py send "Jan Novak" --mode still           # a name that does not move
python3 ledbadge_cli.py send -m "Hello" --mode left --speed 6 -m "~0 LaskaKit" --mode still
python3 ledbadge_cli.py send -i picture.png --scale --mode still
python3 ledbadge_cli.py send "Hi" --output hi.led                # save instead of sending
python3 ledbadge_cli.py send "Hi" --dry-run                      # show the bytes
python3 ledbadge_cli.py send-file hi.led                         # send a .led file or .ledbadge project
```

Each `-m` (text) or `-i` (image) starts a new message, and options after it apply to that
message. `python3 ledbadge_cli.py send --help` lists everything.

## Writing your own software

[PROTOCOL.md](PROTOCOL.md) describes the badge protocol in full, with a worked example.
[examples/minimal_send.py](examples/minimal_send.py) is a short, dependency-free sender to
start from. Like the rest of the repository, it is licensed under the GNU GPL v3.

## License

Copyright (C) 2026 LaskaKit.

This program is free software, distributed under the GNU General Public License,
version 3 or later. See [LICENSE](LICENSE).

The LaskaKit name, the LaskaKit logo and other laskakit.cz trademarks are not covered by
the GPL and may not be used without permission. Third-party components and their licences
are listed in `ledbadge/resources/THIRD_PARTY_NOTICES.txt` and in the app's About dialog.

## Tests

```bash
.venv/bin/pip install pytest
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest
```

Set `LEDBADGE_TEST_FONTLIB=/path/to/fontlib` to also test the pixel fonts.
