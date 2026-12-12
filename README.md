# smartwatch-with-zephyr

My preparation notes for the **Hacktor Watch workshop**: writing Zephyr RTOS firmware for an open-hardware
ESP32-S3 smartwatch. I'm a JavaScript developer with no embedded background, so this repo holds an AI
mentor skill, offline copies of the course pages, and a fully documented toolchain setup.

| | |
|---|---|
| **Event** | [Hacktor Watch: Build Apps for an Open-Hardware Smartwatch with Zephyr](https://luma.com/3jg8to86) (ROSEdu Open Source Workshops) |
| **When / where** | Saturday 2026-12-12, 10:00–18:00 · UPB ACS, Corp EG, Splaiul Independenței 313, București |
| **Workshop guide** | https://ocw.cs.pub.ro/courses/si/workshops/hacktor ([offline copy](.claude/skills/hacktor-watch-mentor/references/ocw/si/workshops/hacktor.md)) |
| **Firmware repo** | https://github.com/hacktorwatch/hacktor-workshop (cloned at `~/zephyrproject/hacktor-workshop`) |
| **My workshop code** | https://github.com/costinEEST/hacktor-watch-steps (one folder per step, see below) |
| **Stack** | ESP32-S3 · Zephyr **v4.4.0** · LVGL 9.5 · C · west · Wi-Fi + MQTT |

### Two repositories

| Repository | What it holds |
|---|---|
| **smartwatch-with-zephyr** (this one) | Everything around the code: the setup log with every command and its output ([setup-log.md](.claude/skills/hacktor-watch-mentor/references/setup-log.md); §24 is the workshop day, step by step), the AI mentor skill for Claude Code and Codex, offline copies of the course pages, datasheet notes, and the helper scripts (`step.py`, `logrun.py`, `shell_send.py`, `emu.py`, `check_docs.py`, …). No firmware of mine. |
| **[hacktor-watch-steps](https://github.com/costinEEST/hacktor-watch-steps)** | The firmware I wrote at the workshop: one folder per step (`step-01/`, `step-02/`, …), each a complete Zephyr app you can build, with that step's logs (personal details replaced) and screenshots. GPL v3, based on [hacktorwatch/hacktor-workshop](https://github.com/hacktorwatch/hacktor-workshop). |

They work together: [`step.py`](.claude/skills/hacktor-watch-mentor/scripts/step.py) here creates and builds the step
folders there ([setup-log §23](.claude/skills/hacktor-watch-mentor/references/setup-log.md)), and setup-log §24 here
explains what each step's code does and how it was checked.

---

## TODO

### Before Saturday

- [ ] Optional: IoT lab 11 → `references/ocw/iothings/laboratoare/2025/lab11.html`, then run `python3 -I scripts/ocw2md.py --sync`
- [ ] Read workshop steps 1–3 in [hacktor.md](.claude/skills/hacktor-watch-mentor/references/ocw/si/workshops/hacktor.md) ahead of time, plus labs [05 (LVGL)](.claude/skills/hacktor-watch-mentor/references/ocw/si/laboratoare/2026/05.md) and [02 (I2C)](.claude/skills/hacktor-watch-mentor/references/ocw/si/laboratoare/2026/02.md)
- [ ] Optional: add `source ~/zephyrproject/env.sh` to the end of `~/.zshrc`, so every terminal (VS Code's too) is ready
- [ ] Pack a USB-C cable that carries **data** (charge-only cables won't flash), e.g. [UGREEN USB4 USB-C cable, 40 Gb/s, 0.8 m, 100 W (US506)](https://www.mobiledirect.ro/cablu-usb-type-c---ugreen-usb4--40gb-s-0-8m-100w-pd--us506-_is2u213x2t2y2.html)

### On Saturday

- [ ] `cp local.conf.example local.conf` in `~/zephyrproject/hacktor-workshop`, then fill in the watch id (from the sticker) and the MQTT broker IP (on the projector). Build once with `-p`.
- [x] Before the first flash: identify the watch and back up its original firmware (done 2026-12-12: ESP32-S3 rev v0.2, 8 MB flash, backup verified, [setup-log §15 g](.claude/skills/hacktor-watch-mentor/references/setup-log.md)) (`esptool chip-id`, `flash-id`, `read-flash … backup/factory-firmware.bin`). Then use the console and shell to see what it's doing: [setup-log §15](.claude/skills/hacktor-watch-mentor/references/setup-log.md).
- [ ] First flash: confirm the Intel-Mac toolchain works on real hardware. The console should start with `*** Booting Zephyr OS build v4.4.0 ***`.
- [ ] Start step 1 in its own folder: `python3 -I scripts/step.py start 1` (`steps/` already initialised; [setup-log §23](.claude/skills/hacktor-watch-mentor/references/setup-log.md))
- [ ] Tell the organisers about the `imu.c` labelling bug in [hacktorwatch/hacktor-workshop](https://github.com/hacktorwatch/hacktor-workshop): at boot the solution prints `LSM6DSL ready (WHO_AM_I 0xff)`, because `src/imu.c` reuses the `WHO_AM_I` variable to read `WAKE_UP_SRC` (line 120) and prints that (line 122). The check itself at line 98 is correct. I'd tell them in person on Saturday rather than file an issue now, since they finished the repo just yesterday (2026-12-09). If they'd like an issue, open one afterwards. Details: [setup-log §12](.claude/skills/hacktor-watch-mentor/references/setup-log.md).

### Later

- [ ] Courses 03–12 have no slides or recordings yet (checked 2026-12-10). When they appear, update [cursuri_links.py](.claude/skills/hacktor-watch-mentor/scripts/cursuri_links.py) (`NOT_PUBLISHED` / `MANUAL`) and download the PDFs.

### Done

- [x] Zephyr v4.4.0 workspace, Python venv, west, Espressif blobs (`~/zephyrproject`)
- [x] ESP32-S3 compiler for an Intel Mac (workaround, see [Known caveat](#known-caveat-intel-mac-toolchain))
- [x] `hacktor-workshop` cloned; `solution` and `step-01` both build with 0 warnings
- [x] AI mentor skill, glossary, hardware notes, workshop facts
- [x] One folder per workshop step, `hacktor-workshop/steps/step-NN`, a git repo of its own, published as [costinEEST/hacktor-watch-steps](https://github.com/costinEEST/hacktor-watch-steps), with each step's logs inside: [step.py](.claude/skills/hacktor-watch-mentor/scripts/step.py) ([setup-log §23](.claude/skills/hacktor-watch-mentor/references/setup-log.md))
- [x] Console, build, flash and emulator output saved to dated log files named by workshop step: [logrun.py](.claude/skills/hacktor-watch-mentor/scripts/logrun.py), `emu.py --log` ([setup-log §22](.claude/skills/hacktor-watch-mentor/references/setup-log.md))
- [x] Skill audited (2026-12-12) after Addy Osmani's *Audit Your Agent Files*: generic advice and repeated facts removed, must-hold rules enforced as permissions, repo rules moved to AGENTS.md ([setup-log §21](.claude/skills/hacktor-watch-mentor/references/setup-log.md))
- [x] The skill reads only what each question needs (2026-12-12): SKILL.md halved, a section reader and a gotchas file, after the *Jev Engineering for Coding Agents* paper ([setup-log §20](.claude/skills/hacktor-watch-mentor/references/setup-log.md))
- [x] The four books in `backup/` searchable by page for the AI mentor: [books.py](.claude/skills/hacktor-watch-mentor/scripts/books.py) ([setup-log §19](.claude/skills/hacktor-watch-mentor/references/setup-log.md))
- [x] Every documented command checked by [check_docs.py](.claude/skills/hacktor-watch-mentor/scripts/check_docs.py) (2026-12-11): it found and fixed a non-existent shell command (`kernel heap`), a missing `cd` in the one-block setup and stale outputs ([setup-log §18](.claude/skills/hacktor-watch-mentor/references/setup-log.md))
- [x] Option 2 build environment (2026-12-11): the official SDK 1.0.1 in a container, in case the Intel-Mac compiler misbehaves ([setup-log §17](.claude/skills/hacktor-watch-mentor/references/setup-log.md))
- [x] ESP32-S3 emulator to try firmware without a watch: boot, shell, fake I2C chips (see [Try it without the watch](#try-it-without-the-watch-emulator))
- [x] Datasheets for step 7 (LSM6DSL) and step 9 (DRV2605): [datasheets/](.claude/skills/hacktor-watch-mentor/references/datasheets/README.md)
- [x] Workshop guide and labs 01–09 saved offline (2026-12-10) with text copies; course 01–02 slides and recordings collected
- [x] Pictures shown in the text copies: 32 in total. 30 were taken out of the saved pages into `NN.assets/`. The guide's step 10 and 11 pictures, which SingleFile missed in two saves, were saved by hand into `hacktor.assets/manual/`
- [x] Compared with lab 01 (official setup guide): added `west packages pip` deps and `west zephyr-export` ([setup-log §11](.claude/skills/hacktor-watch-mentor/references/setup-log.md))

---

## Workshop steps and their TODOs

Everyone builds the same firmware in 11 steps. Each Git tag `step-NN` in `hacktor-workshop` is the code at the
*start* of that step, with numbered `TODO` comments in the source. Details for each TODO are in the guide:
[hacktor.md](.claude/skills/hacktor-watch-mentor/references/ocw/si/workshops/hacktor.md).

| Step | You build | TODOs |
|---|---|---|
| [1](.claude/skills/hacktor-watch-mentor/references/ocw/si/workshops/hacktor.md#step-1-hello) | Hello on the console, your own shell command | 1.1 your own shell command |
| [2](.claude/skills/hacktor-watch-mentor/references/ocw/si/workshops/hacktor.md#step-2-light-up-the-display) | The display lights up and greets you | 2.1 switch the power on · 2.2 backlight · 2.3 say hello |
| [3](.claude/skills/hacktor-watch-mentor/references/ocw/si/workshops/hacktor.md#step-3-touch) | A dot that follows your finger | 3.1 follow the finger · 3.2 register the callback |
| [4](.claude/skills/hacktor-watch-mentor/references/ocw/si/workshops/hacktor.md#step-4-the-dial) | The dial | 4.1 from polar to pixels · 4.2 sixty marks |
| [5](.claude/skills/hacktor-watch-mentor/references/ocw/si/workshops/hacktor.md#step-5-the-hands) | The hands and the date | 5.1 three angles · 5.2 make time pass · 5.3 the date |
| [6](.claude/skills/hacktor-watch-mentor/references/ocw/si/workshops/hacktor.md#step-6-battery) | Battery level | 6.1 ask the fuel gauge · 6.2 show it |
| [7](.claude/skills/hacktor-watch-mentor/references/ocw/si/workshops/hacktor.md#step-7-steps) | Step counter ([LSM6DSL datasheet](.claude/skills/hacktor-watch-mentor/references/datasheets/lsm6dsl.pdf), section 9) | 7.1 who are you? · 7.2 switch the pedometer on · 7.3 read the count |
| [8](.claude/skills/hacktor-watch-mentor/references/ocw/si/workshops/hacktor.md#step-8-sleep-and-wake) | Display off after 30 s, wake on wrist raise | 8.1 notice the user · 8.2 wait, with a deadline |
| [9](.claude/skills/hacktor-watch-mentor/references/ocw/si/workshops/hacktor.md#step-9-vibration) | Vibration ([DRV2605 effects list](.claude/skills/hacktor-watch-mentor/references/datasheets/drv2605.pdf), p. 57) | 9.1 devicetree · 9.2 Kconfig · 9.3 CMake · 9.4 play an effect · 9.5–9.6 use it |
| [10](.claude/skills/hacktor-watch-mentor/references/ocw/si/workshops/hacktor.md#step-10-wi-fi-time-and-notifications) | Real time and notifications over Wi-Fi | 10.1 your settings · 10.2 set the clock · 10.3 show a notification · 10.4–10.5 subscribe and start |
| [11](.claude/skills/hacktor-watch-mentor/references/ocw/si/workshops/hacktor.md#step-11-the-quiz) | The quiz | 11.1 a question arrives · 11.2 a finger lands |

---

## Quick start (every terminal session)

```bash
source ~/zephyrproject/env.sh
```

That one line activates the Python venv and sets `ZEPHYR_BASE` and the Intel-Mac toolchain variables. Then:

```bash
cd ~/zephyrproject
west build -b esp32s3_devkitc/esp32s3/procpu -d build-hacktor hacktor-workshop   # add -p for a clean build
```

```bash
ls /dev/cu.usb*                                                    # find the watch's port
```

```bash
west flash -d build-hacktor --esp-device /dev/cu.usbmodemXXXX
```

```bash
python -m serial.tools.miniterm --dtr 0 --rts 0 /dev/cu.usbmodemXXXX 115200   # console; exit with Ctrl+]
```

Step workflow: one folder per step in `~/zephyrproject/hacktor-workshop/steps/`, my own repo ([setup-log §23](.claude/skills/hacktor-watch-mentor/references/setup-log.md)). From the skill folder:

```bash
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/step.py start 2               # my step-01 + the official step-02 changes
python3 -I scripts/step.py build 2 -p            # logs go to steps/step-02/logs/
python3 -I scripts/step.py start 5 --fresh       # fell behind: the official step-05 only
python3 -I scripts/step.py share-logs 2          # redacted copies of the logs, to publish (raw logs stay out of git)
```

```bash
cd ~/zephyrproject/hacktor-workshop/steps && git add -A && git commit -m "step 1 done"   # keep my work
```

On the watch console: `hello`, `app`, `buzz [1..123]`, `notify <text>`, `quiz`, `kernel thread stacks`, `wifi scan`.

### Try it without the watch (emulator)

[esp-emu](https://github.com/espressif/esp-emulator) emulates the ESP32-S3 and runs the same `zephyr.bin`. Tested with
the workshop firmware: **boot, shell, and fake I2C chips work** (the `solution` firmware read `steps: 42` from a fake
LSM6DSL). There are **no emulated screen, touch, haptics or battery gauge**, so steps 2–6, 8, 9 and 11 can't be seen.

```bash
cd .claude/skills/hacktor-watch-mentor
```

```bash
python3 -I scripts/emu.py                 # interactive console for build-hacktor; quit with Ctrl-C
```

```bash
python3 -I scripts/emu.py --fake-imu 42   # with a fake step counter (workshop step 7)
```

The emulator runs inside the Podman VM. After a reboot, start it first with `podman machine start`
(`emu.py` tells you if you forgot). If it ever keeps running: `podman stop hacktor-emu`. Install details and lessons learned:
[setup-log §12–13](.claude/skills/hacktor-watch-mentor/references/setup-log.md).

### Option 2, only if the Mac's compiler misbehaves: build in a container

The normal build above (option 1) uses a workaround compiler, GCC 12 from SDK 0.17.4, because the workshop's
SDK 1.0.1 has no Intel-Mac build. Option 2 runs the same `west build` in a Linux container that has the official
**SDK 1.0.1 (GCC 14.3)**, on the same `~/zephyrproject`, into its own folder `build-hacktor-sdk101`. You still edit,
flash and use the console on the Mac. Works offline. Tested with the `solution` code: 0 warnings, 8 min from clean.

```bash
podman machine start                                      # after a reboot
```

```bash
cd .claude/skills/hacktor-watch-mentor && python3 -I scripts/container_build.py   # add --pristine for a clean build
```

```bash
cd ~/zephyrproject && west flash -d build-hacktor-sdk101 --no-rebuild --esp-device /dev/cu.usbmodemXXXX
```

Setup, every manual command and the limits: [setup-log §17](.claude/skills/hacktor-watch-mentor/references/setup-log.md).

---

## Repository structure

```
smartwatch-with-zephyr/
├── README.md                          ← this file
├── AGENTS.md                          ← rules for AI agents changing this repo (commits, doc checks); CLAUDE.md imports it
├── CLAUDE.md                          ← one line: @AGENTS.md
├── .gitignore                         ← ignores vendor/, backup/, .venv/, caches (plus C build artifacts)
├── pyproject.toml                     ← Python tooling config: ruff + ty (dev only, no runtime deps)
├── .python-version                    ← Python 3.14 for uv
├── uv.lock                            ← exact tool versions (commit it)
├── .claude/settings.json              ← Claude Code permissions: never erase-flash or west sdk install; ask before flashing or pushing
├── .claude/skills/hacktor-watch-mentor/   ← the AI mentor skill (Claude Code loads it automatically)
│   ├── SKILL.md                       ← who I am, how to teach me, where everything is
│   ├── references/
│   │   ├── glossary.md                ← embedded/Zephyr terms explained with JS comparisons
│   │   ├── hardware.md                ← chips, pins, I2C addresses, design notes
│   │   ├── arm-vs-xtensa.md           ← cheat sheet: Arm Cortex-M vs the watch's Xtensa LX7 CPU
│   │   ├── gotchas.md                 ← known traps by situation (building, flashing, shell, emulator…), loaded per section
│   │   ├── datasheets/                ← LSM6DSL + DRV2605(L) PDFs, README.md with section/page index
│   │   ├── workshop.md                ← agenda, logistics, the hacktor-workshop repo, MQTT topics
│   │   ├── setup-log.md               ← every setup command, explained (incl. version switching)
│   │   └── ocw/                       ← offline copies of ocw.cs.pub.ro (mirrors the URL paths)
│   │       ├── INDEX.md               ← every page: title → online URL → local file
│   │       ├── si/workshops/hacktor.{html,md}   ← the workshop guide (saved), images in hacktor.assets/ (+ manual/: 2 saved by hand)
│   │       ├── si/laboratoare/2026/   ← labs 01–09: NN.html (original) + NN.md (text copy) + NN.assets/ (images)
│   │       ├── si/cursuri/            ← course pages
│   │       │   └── slides/            ← course PDFs + LINKS.md (slides and YouTube links)
│   │       ├── si/{2026,administrativ,res,arh2023}/  ← optional pages (homework, rules, Yocto, archive)
│   │       └── iothings/laboratoare/2025/            ← IoT lab 11 (Zephyr intro)
│   ├── container/Containerfile        ← option 2 build image: Zephyr ci-base + SDK 1.0.1 ESP32-S3 compiler
│   └── scripts/
│       ├── ocw2md.py                  ← saved .html → light .md; --sync lists missing pages
│       ├── emu.py                     ← run a build in the ESP32-S3 emulator (Podman)
│       ├── container_build.py         ← option 2: west build in the SDK 1.0.1 container (Podman)
│       ├── check_docs.py              ← checks every documented command (static, outputs, fresh install, emulator)
│       ├── books.py                   ← search the books in backup/ by page (index, search, toc, show, images)
│       ├── step.py                    ← one folder per workshop step in hacktor-workshop/steps/ (your own repo), with logs per step
│       ├── shell_send.py              ← type commands into the watch's shell without a terminal (scripted, logged checks)
│       ├── logrun.py                  ← run the console, a build or a flash and save its output to ~/zephyrproject/logs/
│       ├── section.py                 ← print one section of a long Markdown file (or list sections with word counts)
│       └── cursuri_links.py           ← builds cursuri/slides/LINKS.md
├── vendor/      (gitignored)          ← clone of Hacktor-Watch-2.0 (hardware + bring-up Zephyr sample)
└── backup/      (gitignored)          ← personal files: four book PDFs (see Resources), README.old.md
    └── text/                          ← books.py's per-page text index of those PDFs (generated)
```

Folders that are still empty (courses, optional pages) don't show up in Git, since Git doesn't track empty folders.

### Outside the repo

| Path | What |
|---|---|
| `~/zephyrproject/` | West workspace: `zephyr/` (v4.4.0), `modules/`, `.venv/`, `env.sh` (~7 GB) |
| `~/zephyrproject/hacktor-workshop/` | The workshop firmware (tags `step-01` … `step-11`, `solution`) |
| `~/zephyrproject/build-hacktor/` | Build output for the workshop firmware |
| `~/zephyrproject/build-hacktor-sdk101/` | Option 2 build output (SDK 1.0.1, built in the container) |
| `~/zephyr-toolchains/` | ESP32-S3 GCC 12 from Zephyr SDK 0.17.4 (Intel-Mac workaround, 210 MB) and esp-emu 1.5.0 (Linux build, 21 MB) |
| `~/zephyrproject/hacktor-workshop/.vscode/` | VS Code config for C: IntelliSense from the build, Zephyr formatting, Cmd+Shift+B build, flash/console tasks, terminals that load `env.sh` ([setup-log §14](.claude/skills/hacktor-watch-mentor/references/setup-log.md)). Gitignored by that repo |
| Podman VM `podman-machine-default` | Linux VM (6 GiB RAM) that runs the emulator's container and option 2's build container (image `hacktor-zephyr:sdk-1.0.1`, 9.1 GB inside the VM; the VM's disk file is 16 GB). **Doesn't start on its own:** run `podman machine start` after a reboot, `podman machine stop` when done |

Every tool, what it does, how to use it and how to check it: [setup-log → Tools at a glance](.claude/skills/hacktor-watch-mentor/references/setup-log.md#tools-at-a-glance).

---

## The AI mentor skill

[`.claude/skills/hacktor-watch-mentor`](.claude/skills/hacktor-watch-mentor/SKILL.md) turns the AI into a tutor that:

- explains embedded concepts through JavaScript comparisons ([glossary](.claude/skills/hacktor-watch-mentor/references/glossary.md)),
- says exactly which file to change (`prj.conf`, `app.overlay`, `CMakeLists.txt`, or `src/*.c`),
- gives hints before solutions for the workshop TODOs,
- reads the real code and local course pages before answering, and says which source (and its date) it used.

Claude Code picks it up automatically in this folder. Just ask, for example: *"Explain TODO 2.1"* or *"what does `GPIO_ACTIVE_LOW` mean?"*.

**Codex** reads skills from `.agents/skills/` instead. A link there points to the same folder, so both agents use one copy. It's not committed, so create it once per clone, from the repo root:

```bash
bash -o pipefail -c 'curl -fsSL https://raw.githubusercontent.com/costinEEST/dotfiles/main/scripts/convert-skill.py | python3 - --sync --target codex'
```

It links `.agents/skills/hacktor-watch-mentor` → `.claude/skills/hacktor-watch-mentor`, adds Codex's `agents/openai.yaml`, and lists both in `.git/info/exclude`. In Codex, start with *"Use $hacktor-watch-mentor"* (2026-12-11).

---

## Course pages (offline copies)

`ocw.cs.pub.ro` blocks automated tools (curl, wget, AI fetchers) with an "Anubis" bot check, so pages are
saved by hand and kept offline. The mapping rule:

```
https://ocw.cs.pub.ro/courses/<path>  →  .claude/skills/hacktor-watch-mentor/references/ocw/<path>.html  (+ .md text copy)
```

To add a page: save it in Firefox with **SingleFile**, rename it to the last part of the URL, move it to its
folder, then run this from the skill folder. It converts the new pages and lists what's still missing:

```bash
cd .claude/skills/hacktor-watch-mentor && python3 -I scripts/ocw2md.py --sync
```

### Labs (saved 2026-12-10)

| Lab | Title | Relevance | Files |
|---|---|---|---|
| 01 | Zephyr RTOS, compilarea unei aplicații simple | ⭐ **setup guide**, hello world on the watch | [text](.claude/skills/hacktor-watch-mentor/references/ocw/si/laboratoare/2026/01.md) · [original](.claude/skills/hacktor-watch-mentor/references/ocw/si/laboratoare/2026/01.html) · [online](https://ocw.cs.pub.ro/courses/si/laboratoare/2026/01) |
| 02 | I2C – Haptics, Accelerometru, Giroscop | ⭐ DRV2605, LSM6DSL → workshop steps 7, 9 | [text](.claude/skills/hacktor-watch-mentor/references/ocw/si/laboratoare/2026/02.md) · [original](.claude/skills/hacktor-watch-mentor/references/ocw/si/laboratoare/2026/02.html) · [online](https://ocw.cs.pub.ro/courses/si/laboratoare/2026/02) |
| 03 | Wi-Fi și Bluetooth Low Energy (BLE) | ⭐ → step 10 | [text](.claude/skills/hacktor-watch-mentor/references/ocw/si/laboratoare/2026/03.md) · [original](.claude/skills/hacktor-watch-mentor/references/ocw/si/laboratoare/2026/03.html) · [online](https://ocw.cs.pub.ro/courses/si/laboratoare/2026/03) |
| 04 | MQTT | ⭐ → steps 10, 11 | [text](.claude/skills/hacktor-watch-mentor/references/ocw/si/laboratoare/2026/04.md) · [original](.claude/skills/hacktor-watch-mentor/references/ocw/si/laboratoare/2026/04.html) · [online](https://ocw.cs.pub.ro/courses/si/laboratoare/2026/04) |
| 05 | LVGL – Interfețe grafice pe ceas | ⭐ display, touch, pedometer → steps 2–5 | [text](.claude/skills/hacktor-watch-mentor/references/ocw/si/laboratoare/2026/05.md) · [original](.claude/skills/hacktor-watch-mentor/references/ocw/si/laboratoare/2026/05.html) · [online](https://ocw.cs.pub.ro/courses/si/laboratoare/2026/05) |
| 06 | QEMU & Tools | embedded Linux | [text](.claude/skills/hacktor-watch-mentor/references/ocw/si/laboratoare/2026/06.md) · [original](.claude/skills/hacktor-watch-mentor/references/ocw/si/laboratoare/2026/06.html) · [online](https://ocw.cs.pub.ro/courses/si/laboratoare/2026/06) |
| 07 | The embedded boot process | embedded Linux | [text](.claude/skills/hacktor-watch-mentor/references/ocw/si/laboratoare/2026/07.md) · [original](.claude/skills/hacktor-watch-mentor/references/ocw/si/laboratoare/2026/07.html) · [online](https://ocw.cs.pub.ro/courses/si/laboratoare/2026/07) |
| 08 | Root filesystem și servicii de sistem | embedded Linux | [text](.claude/skills/hacktor-watch-mentor/references/ocw/si/laboratoare/2026/08.md) · [original](.claude/skills/hacktor-watch-mentor/references/ocw/si/laboratoare/2026/08.html) · [online](https://ocw.cs.pub.ro/courses/si/laboratoare/2026/08) |
| 09 | Kernel Build System | embedded Linux | [text](.claude/skills/hacktor-watch-mentor/references/ocw/si/laboratoare/2026/09.md) · [original](.claude/skills/hacktor-watch-mentor/references/ocw/si/laboratoare/2026/09.html) · [online](https://ocw.cs.pub.ro/courses/si/laboratoare/2026/09) |

⭐ = Zephyr on the Hacktor Watch, directly useful for the workshop. Labs 06–09 cover embedded Linux.

### Courses

Course slides and recordings: [LINKS.md](.claude/skills/hacktor-watch-mentor/references/ocw/si/cursuri/slides/LINKS.md)
(courses 01–02 available; regenerate with `python3 -I scripts/cursuri_links.py`).

---

## Python tooling (for the helper scripts)

The scripts in `.claude/skills/hacktor-watch-mentor/scripts/` use only the Python standard library, so they run
with plain `python3 -I …` and need nothing installed. [uv](https://docs.astral.sh/uv/) manages the *development*
tools only: **ruff** (lint + format) and **ty** (type check). It's configured as in `foliotrace`: `package = false`,
a `dev` dependency group, and the same ruff rule set (`E4 E7 E9 F I B UP SIM RUF`).

This is separate from the Zephyr venv in `~/zephyrproject/.venv` (Python 3.13). That one is for west and the
firmware build. This repo's `.venv` (Python 3.14) is for the scripts' tooling.

```bash
uv sync --locked          # one time: create .venv with the tool versions pinned in uv.lock
```

| Command | What it does |
|---|---|
| `uv run --locked ruff check` | Lint the scripts |
| `uv run --locked ruff format --check` | Check formatting without changing files |
| `uv run --locked ruff format` | Apply formatting |
| `uv run --locked ty check` | Type-check the scripts |

Ruff skips `references/ocw/`, because those `.md` files are generated by `ocw2md.py`.

### Checking the documented commands

[`check_docs.py`](.claude/skills/hacktor-watch-mentor/scripts/check_docs.py) reads every command in the docs and
checks it: that programs, subcommands and options exist (level 1), that documented outputs are still true (2),
that the whole setup works from scratch in a fresh Linux container (3), and that the watch-shell, `esptool` and
`west flash` commands work against the emulator (4). Run it after editing the docs:

```bash
cd .claude/skills/hacktor-watch-mentor && python3 -I scripts/check_docs.py   # levels 1 + 2, ~30 s
```

```bash
cd .claude/skills/hacktor-watch-mentor && python3 -I scripts/check_docs.py --levels 1,2,4   # + emulator (VM running)
```

Levels, conventions and what it found: [setup-log §18](.claude/skills/hacktor-watch-mentor/references/setup-log.md).

---

## Known caveat: Intel-Mac toolchain

Zephyr 4.4 expects **Zephyr SDK 1.0.1**, which has no build for Intel Macs. This machine uses the ESP32-S3 GCC
from SDK 0.17.4 through Zephyr's `cross-compile` mode (set in `~/zephyrproject/env.sh`). It builds the full
workshop firmware cleanly, but it is **untested on a real watch**. If something toolchain-related breaks on
Saturday, mention it to the mentors. A fallback is a Docker/Linux build with SDK 1.0.1, flashing from the Mac.
Details: [setup-log.md §5 and §10](.claude/skills/hacktor-watch-mentor/references/setup-log.md).

---

## Resources

**Workshop and course**
- Event page: https://luma.com/3jg8to86
- Workshop guide: https://ocw.cs.pub.ro/courses/si/workshops/hacktor
- SI course (labs, courses): https://ocw.cs.pub.ro/courses/si. Setup guide: [lab 01](https://ocw.cs.pub.ro/courses/si/laboratoare/2026/01)
- IoT lab 11, Zephyr intro: https://ocw.cs.pub.ro/courses/iothings/laboratoare/2025/lab11

**Hacktor Watch**
- Datasheets: [LSM6DSL](https://www.st.com/resource/en/datasheet/lsm6dsl.pdf) · [DRV2605](https://www.ti.com/lit/ds/symlink/drv2605.pdf) · [DRV2605L](https://www.ti.com/lit/ds/symlink/drv2605l.pdf) (local copies in `references/datasheets/`)
- Hardware, case, and firmware: https://github.com/hacktorwatch/Hacktor-Watch-2.0 (bring-up sample in [`Software/Zephyr`](https://github.com/hacktorwatch/Hacktor-Watch-2.0/tree/main/Software/Zephyr))
- Workshop firmware: https://github.com/hacktorwatch/hacktor-workshop, derived from https://github.com/dantudose/Hacktor_Basic
- Project page and design article: https://dantudose.github.io/projects/hacktor-watch/ · https://dantudose.github.io/articles/building-hacktor-watch/
- Getting started: https://hacktorwatch.github.io/getting-started.html · Website: https://hacktorwatch.com
- Other firmware: https://github.com/radupascale/smartwatch-licenta · NuttX port: https://github.com/radupascale/hectorwatch-nuttx

**Zephyr**
- Docs: https://docs.zephyrproject.org/4.4.0/ · [Beyond the Getting Started Guide](https://docs.zephyrproject.org/latest/develop/beyond-GSG.html)
- [Zephyr RTOS Workspace Setup Cheat Sheet](https://mcuoneclipse.com/2026/11/13/zephyr-rtos-workspace-setup-cheat-sheet-west-sdk-python-build-tools/) (MCU on Eclipse, Nov 2026): the same setup flow, compared step by step with ours in [setup-log §16](.claude/skills/hacktor-watch-mentor/references/setup-log.md)
- [Practical Zephyr](https://interrupt.memfault.com/blog/practical_zephyr_basics) (Martin Lampacher, Memfault Interrupt blog): a tutorial series, recommended by the cheat sheet
- ESP32 emulator: https://github.com/espressif/esp-emulator · [support matrix](https://github.com/espressif/esp-emulator/blob/main/docs/guides/FEATURES.md#support-matrix) · [browser version](https://espressif.github.io/esp-emulator/)
- *Zephyr RTOS Cookbook* (Jamil, Bourjilat, Packt): [book page](https://www.packtpub.com/en-us/product/zephyr-rtos-cookbook-9781807429164) · [code samples](https://github.com/PacktPublishing/Zephyr-RTOS-Cookbook) · local copy in `backup/` (not committed), searchable by page with `books.py` ([setup-log §19](.claude/skills/hacktor-watch-mentor/references/setup-log.md))

**Same chip, other framework (after the workshop)**
- [ESP32-S3 Bench Guide](https://ionloft.com/esp-labs/#/?lang=en) ([web app source](https://github.com/agharsallah/esp-labs-web), [firmware](https://github.com/agharsallah/esp-labs), MIT): 32 hands-on labs for an ESP32-S3-DevKitC-1 N16R8. They cover display and buttons, Wi-Fi, RFID/NFC, Bluetooth LE and sound, with I2C sensors planned. The firmware is **Arduino-ESP32 on PlatformIO**, not Zephyr, and the board is a dev kit, not the watch. The in-browser "simulators" are interactive widgets: they explain what the firmware does, but they don't run your firmware the way esp-emu does. In Dec 2026, 7 of the 32 labs were marked as tested on a board and most of the rest as built but not yet flashed. Good for:
  - its **board tour and "Go inside the chip"** pages, as a visual explanation of the ESP32-S3: cores, flash and PSRAM, the BOOT button on GPIO 0, the USB ports, and the antenna;
  - the **Bluetooth LE labs (B1–B8)**, as a second explanation of advertising, connecting and pairing after the workshop's BLE step (step 10, course lab 03);
  - comparing the same idea in Arduino and Zephyr, for example its lab 03 (ST7789 screen over SPI) against workshop step 2 (GC9A01 over SPI). The Arduino code calls a library directly; Zephyr goes through devicetree and a driver.
  
  Don't copy its code or pin numbers into the watch app: different framework, different board wiring.

**Below Zephyr (after the workshop)**
- *Bare-Metal Embedded C Programming* (Israel Gbati, Packt, Sep 2024, 448 pages): [book page](https://www.packtpub.com/en-us/product/bare-metal-embedded-c-programming-9781835463567) · [code samples](https://github.com/PacktPublishing/Bare-Metal-Embedded-C-Programming) · local copy in `backup/` (not committed), searchable by page with `books.py`. Firmware for an ARM STM32F4 board (NUCLEO-F411) written from scratch, with no RTOS and no vendor libraries: reading datasheets, building registers from memory addresses, then drivers for every common peripheral. Written for experienced engineers and for software developers moving into embedded. Not needed for Saturday, but it explains what Zephyr does for you.

| Chapters | Topic | Where Zephyr / the workshop does it for you |
|---|---|---|
| 1–2 | Tools (STM32CubeIDE), datasheets, peripheral registers from memory addresses | The ESP32-S3 HAL; how to read the LSM6DSL datasheet in step 7 |
| 3–5 | The build process, GNU toolchain, linker script and startup file, Make | `west build` + CMake, Zephyr's linker scripts; why `dram0` is at 83% |
| 6 | CMSIS: describing registers with C structs | Zephyr's devicetree + driver headers |
| 7–9 | GPIO, SysTick, general-purpose timers | `gpio_pin_set_dt()`, `k_msleep()`, `k_timer` |
| 10–13 | UART, ADC, SPI, I2C | The console/shell; SPI for the display (step 2); I2C for touch, battery, IMU, haptics (steps 3, 6, 7, 9) |
| 14–16 | External interrupts, real-time clock, watchdog | GPIO callbacks (touch, IMU wake-up); the watch clock |
| 17–18 | DMA, low-power modes and wake-up | Display transfers; display sleep and wake (step 8) |

Video courses by the same author, Israel Gbati (Packt, 2026). All three use an **STM32** board, STM32CubeIDE and bare-metal C: no Zephyr, no ESP32.

| Course | Length | What it covers | Link to the Hacktor Watch |
|---|---|---|---|
| [Wearable Innovations: Engineering Smartwatches from Scratch](https://www.packtpub.com/en-us/product/wearable-innovations-engineering-smartwatches-from-scratch-9781808493072) | 17 h 4 min | Health-tracking basics (PPG, heart rate, SpO2). UART, timebase, ADC, SPI and I2C drivers. A MAX30102 pulse-oximeter driver and its heart-rate and SpO2 algorithms. RTC clock and alarms. Shows the readings live on a GC9A01 round display. | **Closest match.** Same round display (GC9A01, step 2) and the same "clock + sensor + screen" project. Its I2C register and burst reads mirror step 7. The watch has no pulse sensor. |
| [Advanced Data Structures and Peripheral Integration for Microcontrollers](https://www.packtpub.com/en-us/product/advanced-data-structures-and-peripheral-integration-for-microcontrollers-9781808493690) | 9 h 45 min | Memory (SRAM, Flash, endianness), static vs `malloc` allocation, bit packing, linked lists, memory pools, linear, circular and priority queues, all wired to UART, ADC, DMA and RTC. | Explains what Zephyr gives you ready-made: `k_msgq`, `k_fifo`, `k_mem_slab`, ring buffers. Useful context for the RAM budget (dram0 at 83%). |
| [AI-Assisted Embedded Driver Engineering](https://www.packtpub.com/en-us/product/ai-assisted-embedded-driver-engineering-9781808499074) | 7 h 16 min | Spec-first driver work with an AI assistant in VS Code: reference GPIO and UART drivers, aligning the AI to project standards, small reviewable patches, then timer/PWM, ADC and EXTI drivers with test harnesses and logs. | Same idea as this repo's mentor skill: give the AI the project's rules, ask for small diffs, verify on the target. |

**AI agents**
- [Audit Your Agent Files](https://www.oreilly.com/radar/audit-your-agent-files/) (Addy Osmani, O'Reilly Radar, 2026-12-11): agent files go stale as models improve. Keep only what the model can't infer, enforce must-hold rules with tests, hooks or permissions, audit with `/doctor` every few weeks. What this repo did with it: [setup-log §21](.claude/skills/hacktor-watch-mentor/references/setup-log.md).
- *Jev Engineering for Coding Agents* ([PDF](https://jevforagents.com/media/Jev-Engineering-for-Coding-Agents.pdf), Sep 2026, 12 pages): an independent summary of Diogo Almeida's (TypeSafe) design notes. Reading and searching take about two thirds of a coding agent's tokens; the fix is to assemble context per question instead of letting it pile up. What this repo's skill took from it: [setup-log §20](.claude/skills/hacktor-watch-mentor/references/setup-log.md).

**Debugging and Arm (after the workshop)**

Both books are about **Arm** chips. The watch's ESP32-S3 is an **Xtensa** chip, so the ideas carry over, but the register names, fault handlers and tools don't. What applies and what doesn't, and how to read a crash on the watch: [setup-log §15 f](.claude/skills/hacktor-watch-mentor/references/setup-log.md). The two CPUs compared side by side (registers, register windows, instructions, crashes, debugging): [Arm vs Xtensa cheat sheet](.claude/skills/hacktor-watch-mentor/references/arm-vs-xtensa.md). Local copies in `backup/` (not committed), searchable by page with `books.py`.

- *Practical Debugging for Embedded ARM Systems* (Nino Vidović, Packt, Apr 2026, 178 pages): [book page](https://www.packtpub.com/en-us/product/practical-debugging-for-embedded-arm-systems-9781806673100) · [code samples](https://github.com/PacktPublishing/-Practical-Debugging-for-Embedded-ARM-Systems). Debugging Cortex-M microcontrollers with a SEGGER J-Link and the Ozone debugger, on STM32 examples. Short and practical; the closest of the four books to what goes wrong on Saturday.

  | Chapters | Topic | On the Hacktor Watch |
  |---|---|---|
  | 1–2 | History of debugging; debug interfaces (JTAG, SWD) and what a debug setup costs | The ESP32-S3 has a built-in USB-JTAG on the same USB-C cable: no probe needed |
  | 3 | Boot and reset states, disassembly, debug symbols, breakpoints, `printf` over UART/SWO/RTT, registers, memory, call stack | `printk` and the Zephyr shell over USB (setup-log §15); `zephyr.elf` keeps the symbols |
  | 4 | Software and hardware tracing (ITM, ETM), live variables, power profiling, RTOS awareness, monitor mode | Zephyr's `kernel thread list`; logging levels in `prj.conf` |
  | 5 | Crash analysis (HardFault), watchdogs, RTOS multitasking pitfalls, memory leaks, buffer overflows, null pointers, communication errors | A Zephyr fatal error prints the faulting address and thread instead of a HardFault; I2C error codes such as -5 (EIO, no answer) and -19 (ENODEV) in steps 3–9 |

- *Reverse Engineering Armv8-A Systems* (Austin Kim, Packt, Aug 2025, 447 pages): [book page](https://www.packtpub.com/en-us/product/reverse-engineering-armv8-a-systems-9781835088920) · [code samples](https://github.com/PacktPublishing/Reverse-Engineering-Armv8-A-Systems). Reading and analysing 64-bit Arm binaries on Linux, with a Raspberry Pi and QEMU: Arm64 instructions, the ELF format, static analysis (readelf, objdump, Ghidra, IDA), dynamic analysis (GDB, uftrace), then TrustZone and Arm security features. Written for system software engineers and security researchers. The furthest from the watch: phone- and server-class chips running Linux, not a microcontroller running an RTOS. The parts that apply to any firmware: chapter 2 (ELF, the format of `zephyr.elf`) and chapter 9 (basic static analysis: symbols, sections, disassembly).
