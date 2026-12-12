# Workshop facts

Event: https://luma.com/3jg8to86, "Hacktor Watch: Build Apps for an Open-Hardware Smartwatch with Zephyr"

- **When:** Saturday 2026-12-12, 10:00–18:00 EET
- **Where:** UPB ACS, Corp EG, Splaiul Independenței 313, București. The room is announced to confirmed participants.
- **Organizers:** ROSEdu (Open Source Workshops series), supported by Keysight. Hosts: Răzvan Deaconescu and Dan Tudose.
- **Format:** 20 participants, one watch each, working in pairs. At the end all apps are merged into one shared firmware, followed by a live game across all 20 watches.

## Agenda

| Time | |
|---|---|
| 10:00–11:30 | Project overview and onboarding |
| 11:30–13:30 | Hands-on |
| 13:30–14:30 | Pizza |
| 14:30–17:30 | Hands-on |
| 17:30–18:00 | Outcomes and wrap-up |

## Project tracks

Custom watchface · gesture controls + haptic feedback · phone notifications over BLE · audio · Zephyr board support (upstream contribution)

## Stack

ESP32-S3 · Zephyr RTOS **4.4** · LVGL 9.5 · BLE GATT, Wi-Fi, MQTT · west, Zephyr SDK, C, Git/GitHub

## Bring / prepare (from the workshop page, `ocw/si/workshops/hacktor.md` → "Before the workshop")

- Zephyr **v4.4.0** in `~/zephyrproject` with `.venv` (lab 01, sections 2 and 3)
- Zephyr **SDK 1.0.1**, only the `xtensa-espressif_esp32s3_zephyr-elf` toolchain. The page says older SDKs (e.g. 0.16) don't work.
- `west blobs fetch hal_espressif` (step 10 fails without it)
- Clone and build the workshop code. Success = `Successfully created ESP32-S3 image`:
  `git clone https://github.com/hacktorwatch/hacktor-workshop` into `~/zephyrproject`, then
  `west config build.board esp32s3_devkitc/esp32s3/procpu` and `west build -p -d build-hacktor hacktor-workshop`
- A USB-C cable that carries **data**

## Workshop firmware repo: https://github.com/hacktorwatch/hacktor-workshop

- Builds with **stock Zephyr v4.4.0** and SDK 1.0.1. GPL-3.0, derived from `dantudose/Hacktor_Basic`.
- Git tags `step-01` … `step-11` and `solution`. Each tag is the code as you *start* that step, with numbered `TODO` comments.
  `git switch -c mywatch step-01`, then after each step: `git add -A && git commit -m "step N done"` and `git merge -X theirs step-0N+1`.
  To skip ahead or recover: `git switch -C mywatch step-05`. (That's the guide's way; this repo uses one folder per step
  instead: setup-log §23.)
- Location expected by the guide: `~/zephyrproject/hacktor-workshop` (next to `zephyr/`). Personal settings (name, watch id, Wi-Fi) go in `local.conf`
  (copy from `local.conf.example`, git-ignored). After creating it, build once with `-p`.
- Build/flash/console: `west build -b esp32s3_devkitc/esp32s3/procpu -d build-hacktor hacktor-workshop`,
  `west flash -d build-hacktor --esp-device PORT`, `python -m serial.tools.miniterm --dtr 0 --rts 0 PORT 115200` (exit with `Ctrl+]` before flashing again).
- Shell commands: `hello`, `app`, `buzz [1..123]`, `notify <text>`, `quiz`, `kernel thread stacks`, `wifi scan`.
- Rule: **LVGL isn't thread-safe.** Outside the UI thread, wrap calls in `lvgl_lock()`/`lvgl_unlock()` or use `ui_call()`.
- `tools/` (laptop side): mosquitto broker, `hub.py` (projector page + quiz), `fakewatch.py`, `notify.py`, `screenshot.py`. MQTT topics are under `hacktor/...` (see the repo README).

Lineage: `dantudose/Hacktor_Basic` (Mar–Apr 2026, original bring-up) → `Hacktor-Watch-2.0/Software/Zephyr` (copy with Zephyr 4.4 fixes) → `hacktor-workshop` (the 11-step firmware).

## Related links

- Workshop page: http://ocw.cs.pub.ro/courses/si/workshops/hacktor
- IoT Things lab 11 (Zephyr intro): https://ocw.cs.pub.ro/courses/iothings/laboratoare/2025/lab11
- Other Hacktor firmware: https://github.com/radupascale/smartwatch-licenta, https://github.com/radupascale/hectorwatch-nuttx
- Book code: https://github.com/PacktPublishing/Zephyr-RTOS-Cookbook
