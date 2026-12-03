# LED badge protocol

This describes how to program the LED name badges sold by
[LaskaKit](https://www.laskakit.cz/en/bluetooth-led-badge/) (11 x 46 LEDs, single colour) and
other badges of the same family. It is enough to write your own software for them, in any
language.

Ready-made code you can use instead:

* `ledbadge_cli.py`: command-line tool (also built as a single executable by the packaging
  scripts). Run `ledbadge-cli --help`.
* `examples/minimal_send.py`: about 130 lines, standard library only on Linux. A good starting
  point for your own program.
* `ledbadge/core/protocol.py`: the implementation the app uses.

Contents: [Overview](#overview) | [USB connection](#usb-connection) | [Data stream](#data-stream) |
[Header](#header-64-bytes) | [Bitmap data](#bitmap-data) | [Worked example](#worked-example) |
[Limits](#limits) | [.led files](#led-files) | [Serial badges](#serial-badges) |
[Notes](#notes-and-open-questions)

## Overview

* The badge stores up to **8 messages**. Each message is a bitmap (11 rows high on the
  LaskaKit badge) of any width up to 4096 columns, with its own display mode, speed, flash
  and border settings.
* You always send **all 8 message slots at once**. A message with length 0 is empty.
  Anything previously stored is replaced.
* The badge does the scrolling and animation itself. You only send pictures and settings,
  never text: turning text into pixels is the sender's job.
* Communication is **one-way**: the host writes, the badge does not answer.

## USB connection

| Item          | Value                                                                |
|---------------|----------------------------------------------------------------------|
| Device class  | USB HID (no driver needed on any system)                             |
| Vendor ID     | `0x0416`                                                             |
| Product ID    | `0x5020`                                                             |
| Transfer      | HID output reports, **64 bytes** each, report ID **0**               |

Split the data stream into 64-byte pieces and write each one as an output report.
Zero-pad the last piece to 64 bytes. With most HID APIs you write 65 bytes: a leading `0x00`
(the report ID) followed by the 64 data bytes:

* Linux hidraw: `write(fd, b"\x00" + chunk)` on `/dev/hidrawN`
* hidapi (C, Python, ...): `hid_write(dev, buf, 65)` with `buf[0] = 0`
* Windows: `WriteFile` with a 65-byte buffer, first byte 0

No delay between reports is needed. On Linux, find the right `/dev/hidrawN` by reading
`/sys/class/hidraw/hidrawN/device/uevent` and looking for `HID_ID=0003:00000416:00005020`.
Non-root access needs a udev rule such as the one in `99-led-badge.rules`.

## Data stream

```
+--------------------+----------------------+----------------------+-----
| header (64 bytes)  | message 1 bitmap     | message 2 bitmap     | ...
+--------------------+----------------------+----------------------+-----
```

The bitmaps follow the header back to back, in message order. Empty messages take no space.

## Header (64 bytes)

All multi-byte numbers are big-endian. "Message n" counts from 1.

| Offset | Size | Content                                                                 |
|-------:|-----:|-------------------------------------------------------------------------|
| 0      | 4    | ASCII `wang` (`77 61 6e 67`), marks the start of a transfer               |
| 4      | 1    | `0x00`                                                                  |
| 5      | 1    | Brightness: `level << 4`, see below                                     |
| 6      | 1    | Flash bitmask: bit 0 = message 1 ... bit 7 = message 8. 1 = blink        |
| 7      | 1    | Border bitmask, same layout. 1 = animated border around the message     |
| 8      | 8    | Mode and speed, one byte per message: `mode \| ((speed - 1) << 4)`       |
| 16     | 16   | Length of each message in **8-column groups**, 2 bytes per message       |
| 32     | 2    | `0x00 0x00`                                                             |
| 34     | 1    | Address mode: 0 = none, 1 = write address, 2 = send to address           |
| 35     | 2    | Address (0-9999), used when byte 34 is 1 or 2                           |
| 37     | 1    | `0x00`                                                                  |
| 38     | 6    | Date and time: year / 100, month, day, hour, minute, second              |
| 44     | 1    | "Security code", normally `0x00`                                        |
| 45     | 19   | `0x00`                                                                  |

**Brightness** (byte 5, high nibble):

| Value  | Level |
|--------|-------|
| `0x00` | 100%  |
| `0x10` | 75%   |
| `0x20` | 50%   |
| `0x30` | 25%   |

**Modes** (bytes 8-15, low nibble):

| Value | Mode           | Behaviour                                                      |
|------:|----------------|----------------------------------------------------------------|
| 0     | Scroll left    | Text moves in from the right                                   |
| 1     | Scroll right   | Text moves in from the left                                    |
| 2     | Scroll up      | Each screenful slides in from below                            |
| 3     | Scroll down    | Each screenful slides in from above                            |
| 4     | Still          | Shown without moving. Wider bitmaps are shown screen by screen  |
| 5     | Animation      | The bitmap is a strip of 48-column frames, played in sequence   |
| 6     | Drop / pile up | Pixels fall into place                                         |
| 7     | Curtain        | Revealed from the middle outwards                              |
| 8     | Laser          | Drawn column by column with a "laser" beam                     |

**Speed** (bytes 8-15, bits 4-6): stored as `speed - 1`, where speed 1 is slowest and 8 is
fastest. Example: mode still (4) at speed 4 gives `0x34`.

**Address** (bytes 34-36): only for addressable badges used in groups. "Write address" stores
the address in the badge (connect only one badge when doing this). "Send to address" makes
only the badge with that address accept the data. Plain badges ignore these bytes; send zeros.

**Date and time** (bytes 38-43): the vendor software sends the current local time, with the
year field set to `year / 100` (so `20` = 0x14 in 2026). It is not known to matter; sending
the time as shown is the safe choice.

## Bitmap data

Each message is a bitmap `rows` pixels high (11 on the LaskaKit badge) and `8 * length`
columns wide, where `length` is the value in the header. Pad the width with dark columns to a
multiple of 8.

The data is **column-group major**: the first 8 columns of every row, then the next 8
columns of every row, and so on.

```
for group in 0 .. length-1:          # 8-column groups, left to right
    for row in 0 .. rows-1:          # top to bottom
        one byte: columns group*8 .. group*8+7 of this row,
                  most significant bit = leftmost column, 1 = LED on
```

So each group takes `rows` bytes, and a message takes `length * rows` bytes
(`length * 11` on the LaskaKit badge).

**Colour (RGB) badges** send 3 bytes per row instead of 1, in the order **blue, green, red**,
each with the same bit layout. A message then takes `length * rows * 3` bytes. The LaskaKit
badge is single colour, so this does not apply to it.

## Worked example

One message on an 11-row badge: the letter H in the first 8 columns, mode still, speed 4,
100% brightness, sent on 3 December 2026 at 09:30:00.

```
row  columns 0-7   byte
 0   ........      00
 1   ........      00
 2   .#...#..      44
 3   .#...#..      44
 4   .#...#..      44
 5   .#####..      7c
 6   .#...#..      44
 7   .#...#..      44
 8   .#...#..      44
 9   ........      00
10   ........      00
```

The full stream is 75 bytes: the header plus one 11-byte group.

```
000000  77 61 6e 67 00 00 00 00 34 30 30 30 30 30 30 30   wang, brightness, flash, border, modes
000010  00 01 00 00 00 00 00 00 00 00 00 00 00 00 00 00   lengths: message 1 = 1 group
000020  00 00 00 00 00 00 14 0c 03 09 1e 00 00 00 00 00   address (none), date/time
000030  00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00
000040  00 00 44 44 44 7c 44 44 44 00 00                  bitmap of message 1
```

Bytes 9-15 are `0x30` (mode 0, speed 4) for the empty messages; any value works there.
Over USB this becomes two reports: bytes 0-63, and bytes 64-74 followed by 53 zero bytes.

## Limits

* At most 8 messages.
* The vendor software allows up to 512 groups (4096 columns) per message and caps the total
  of all messages at 2560 groups. The badge's real memory limit has not been measured; stay
  within these numbers.
* An animation frame (mode 5) is 48 columns wide (6 groups).

## .led files

The vendor software can save the data instead of sending it: a `.led` file is exactly the
data stream described above (header plus bitmaps), without the USB report ID bytes or
padding. To send one, split it into 64-byte reports as usual
(`ledbadge-cli send-file file.led` does this).

## Serial badges

Some older badges appear as a serial (COM) port instead of a USB HID device.

**Colour serial badges** use 115200 baud, 8 data bits, no parity, 2 stop bits, DTR on. They
take the same stream as USB, written as: the 4 bytes `wang`, the other 60 header bytes, a
pause of about 1.4 s, then the rest in 64-byte pieces about 10 ms apart.

**Single-colour serial badges** use a different, older format at 1200 baud, 8N1, DTR on.
Packets are about 30 ms apart, with a 1 s pause after the second:

1. `hello` followed by one brightness byte (0 = 100% ... 3 = 25%).
2. A 47-byte header:

   | Offset          | Content                                                              |
   |-----------------|----------------------------------------------------------------------|
   | 0               | 0                                                                    |
   | 1-8             | per message: `(speed-1) << 4`, plus 0x08 for flash, 0x80 for border, plus the mode if it is below 8 |
   | 9 and 43        | address mode: 0x55 none, 0x33 write address, 0xAA send to address     |
   | 10 + 4n, 11 + 4n | start of message n (0-based) in groups, 2 bytes                      |
   | 12 + 4n, 13 + 4n | length of message n in groups, 2 bytes                               |
   | 42              | bit n set when message n uses mode 8                                 |
   | 44-45           | address                                                              |

3. One packet per pixel row, top row first: for that row, the bytes of every group of every
   message, in message order (row-major, unlike the USB format).
4. A single `0x00` byte.

## Notes and open questions

* Verified on hardware so far: sending text to the LaskaKit badge over USB. The other fields
  follow the vendor software's behaviour and should be treated as documented but not yet
  individually tested.
* The meaning of the security code (byte 44) is unknown. The vendor software fetched it from a
  local licensing service and normally sends 0.
* The date and time fields' purpose is unknown.
* The badge does not report errors. If nothing changes after sending, check that the badge is
  switched on and connected as `0416:5020` (`lsusb` on Linux).
* The product is sold as a Bluetooth LED badge. This document covers only the USB and serial
  connections.

---

Copyright (C) 2026 LaskaKit. This document is licensed under the GNU GPL v3 or later; see [LICENSE](LICENSE).
