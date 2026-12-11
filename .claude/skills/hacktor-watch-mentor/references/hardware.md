# Hacktor Watch 2.0 hardware

Datasheets (local PDFs + page index): [datasheets/README.md](datasheets/README.md): LSM6DSL, DRV2605, DRV2605L.
Schematic: `vendor/Hacktor-Watch-2.0/Hardware/hacktor_watch2.pdf` (in the repo root's gitignored clone).

Sources: the README of https://github.com/hacktorwatch/Hacktor-Watch-2.0 and `Software/Zephyr/app.overlay`. A local clone is in `vendor/Hacktor-Watch-2.0/` once it has been cloned. Check this file against the clone, since the clone is the source of truth.

## Main parts

| Part | Chip | Bus / address | Notes |
|---|---|---|---|
| MCU | ESP32-S3 (dual-core Xtensa LX7, 240 MHz, Wi-Fi + BLE) | — | Zephyr board target `esp32s3_devkitc/esp32s3/procpu`: the firmware runs on the first core only (`CONFIG_MP_MAX_NUM_CPUS=1`). Xtensa, not Arm: crashes print `EXCCAUSE` + `PC` (setup-log §15 f; CPU details in `arm-vs-xtensa.md`) |
| Display | GC9A01, 1.28" round, 240×240, RGB565 | SPI2 (MIPI-DBI 4-wire), 20 MHz | Rotated 180° in devicetree, `display-inversion` |
| Touch | CST816T (driver `hynitron,cst8xx`) | I2C1 `0x15` | IRQ GPIO1 (active-low), RST GPIO2 |
| IMU | LSM6DSL (accelerometer + gyroscope) | I2C1 `0x6a` | INT1 GPIO17, INT2 GPIO14. In the sample it is only a generic `i2c-device` node. |
| Fuel gauge | MAX17048 | I2C1 `0x36` | Zephyr driver `maxim,max17048` |
| Haptics | DRV2605 | I2C (see the schematic) | Not in the sample overlay yet |
| Audio out | MAX98357 I2S amplifier + speaker | I2S | Not in the sample overlay yet |
| Microphone | LMD2718T261 | see the schematic | Not in the sample overlay yet |
| External flash | W25Q256 (32 MB) | SPI | |
| PSRAM | ESP-PSRAM64H (8 MB) | | |
| Charger | BQ24040 | — | Charge status on GPIO21 (active-low) |
| Power | 2× RT6160 buck-boost, LiPo (**250 mAh**: project page and article, battery label "3.7 V 250 mAh"; the repo README says 200 mAh), USB-C | | |

## Pin map (from app.overlay)

| Signal | GPIO |
|---|---|
| LCD SCK / MOSI / MISO | 12 / 11 / 13 |
| LCD CS | 4 |
| LCD DC (data/command) | 5 |
| LCD RST | 3 (active-low) |
| LCD backlight | 7 |
| LCD power enable | 18 |
| I2C1 SDA / SCL | 8 / 9 |
| Touch INT / RST | 1 / 2 |
| IMU INT1 / INT2 | 17 / 14 |
| Charger status | 21 |
| BOOT button | 0 |

Note: the sample's README says "SPI3", but the overlay actually uses **SPI2** (FSPI) and disables SPI3. Trust the overlay.

## USB

The watch exposes the ESP32-S3's built-in **USB Serial/JTAG** interface. On macOS it appears as `/dev/cu.usbmodem*`. The Zephyr console and shell run over it at 115200 baud.

One USB-C cable does everything: flashing, the console and shell, JTAG debugging, and charging the battery.

- **This Mac:** its ports are USB-C (Thunderbolt/USB4), so a USB-C to USB-C cable plugs in directly, with no adapter. macOS needs **no driver**: the chip speaks USB itself, there's no USB-serial chip (CH340, CP210x) in between.
- **Cable:** it must carry data. Charge-only cables power the watch but no port appears. Speed doesn't matter: the ESP32-S3's USB is Full Speed (12 Mbit/s), so any data cable works and a USB4 cable is far more than needed.
- **The port comes and goes:** each reset (flashing, the RESET button, a crash) makes the chip leave USB and come back. A console window then loses the connection: open it again. The number in `/dev/cu.usbmodem…` depends on which Mac port you use; check with `ls /dev/cu.usbmodem*`.
- **Flashing needs no buttons:** esptool switches the chip into its ROM download mode over USB by itself.
- **If flashing fails** ("no serial data received", or no port appears because the firmware hangs early), force download mode by hand: hold **BOOT**, press and release **RESET**, then release BOOT. The ROM bootloader takes over whatever firmware is on the watch, a port appears, and `west flash` works again. Press RESET afterwards to start the new firmware.

## Design notes (from Dan Tudose's article, 2026-11-05)

Source: https://dantudose.github.io/articles/building-hacktor-watch/ (project page: https://dantudose.github.io/projects/hacktor-watch/)

- Designed by Dan Tudose and student Radu Pascale. The goal is a watch that is open end to end, with access to raw sensor data.
- Motion sensor, microphone, and speaker sit behind **software-controlled power switches**: they are powered only when needed. On the watch, GPIO18 switches the 3V3_2 rail for the display, touch, and haptics.
- RAM is tight: 512 KB internal, and one full 240×240 frame is about 115 KB.
- Intended behavior: the display stays dark and wakes for 10–15 s on a wrist tilt. **Step counting runs inside the IMU** (LSM6DSL pedometer) to save power.
- Power use is profiled with a Nordic Power Profiler Kit II. No mA figures are published.
- The watch also runs Arduino and NuttX (https://github.com/radupascale/hectorwatch-nuttx). Getting-started guide: https://hacktorwatch.github.io/getting-started.html
