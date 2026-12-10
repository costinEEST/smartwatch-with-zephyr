# Datasheets

Manufacturer manuals for the chips you program at register level in the workshop. Downloaded with curl
on 2026-12-10 from the vendors' public URLs (the ones the workshop guide and lab 05 link to).

| File | Chip | Online | Pages | SHA-256 (first 16) |
|---|---|---|---|---|
| [lsm6dsl.pdf](lsm6dsl.pdf) | ST LSM6DSL: accelerometer + gyroscope + pedometer, I2C `0x6a` | https://www.st.com/resource/en/datasheet/lsm6dsl.pdf | 114 | `3449f752fff3bc69` |
| [drv2605.pdf](drv2605.pdf) | TI DRV2605: haptic (vibration) driver. **The chip on the watch** (DRV2605YZFR) | https://www.ti.com/lit/ds/symlink/drv2605.pdf | 65 | `1207dc57a2b21629` |
| [drv2605l.pdf](drv2605l.pdf) | TI DRV2605L: low-voltage variant, same effect library (lab 02 says "DRV2605(L)") | https://www.ti.com/lit/ds/symlink/drv2605l.pdf | 76 | `0597de48de2dd1d0` |

To refresh a file: `curl -fsSL -o lsm6dsl.pdf <online URL>` in this folder.

The watch schematic (how each chip is wired): [hacktor_watch2.pdf on GitHub](https://github.com/hacktorwatch/Hacktor-Watch-2.0/blob/main/Hardware/hacktor_watch2.pdf),
with a local copy in the gitignored clone at `vendor/Hacktor-Watch-2.0/Hardware/hacktor_watch2.pdf` (repo root).

## Where to look

### LSM6DSL: workshop step 7 (step counter), step 8 (wrist wake)

| What | Section | PDF page |
|---|---|---|
| Register address map (all registers on one table) | 8, Table 19 | 48 |
| Register descriptions (the guide sends you here) | 9 | 52 |
| `WHO_AM_I` (`0x0F`): always reads `0x6A` | 9.12 | 59 |
| `CTRL1_XL` (`0x10`): accelerometer on + sample rate | 9.13 | 60 |
| `CTRL3_C` (`0x12`): consistent multi-byte reads (BDU) | 9.15 | 62 |
| `CTRL10_C` (`0x19`): embedded functions + pedometer enable | 9.22 | 68 |
| `STEP_COUNTER_L` / `_H` (`0x4B` / `0x4C`): step count, low byte first | 9.64–9.65 | 82–83 |
| Tilt and wrist-tilt detection (step 8 idea) | 2.1–2.2 | 16–17 |
| `WRIST_TILT_IA` (`0x55`) and wrist-tilt settings | 9.74, 12 | 86, 108 |
| I2C protocol (how a register read/write looks on the bus) | 6.3 | 38 |

### DRV2605: workshop step 9 (vibration), `buzz [1..123]`

| What | DRV2605 | DRV2605L |
|---|---|---|
| Overview | 7.1, p. 10 | 8.1, p. 11 |
| Register map | 7.6, p. 33 | 8.6, p. 35 |
| **Waveform library effects list** (the 123 effects `buzz` plays, e.g. 1 = "Strong Click - 100%") | 11.2, p. 57 | p. 63 |
| Application and implementation | 8, p. 49 | 9, p. 55 |

In the workshop, Zephyr's upstream DRV2605 driver does the register work (step 9). You need the datasheet
mainly for the effects list, to choose effect numbers for `haptic_play_sequence()`.
