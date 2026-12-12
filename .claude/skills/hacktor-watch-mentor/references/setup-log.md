# Setup log: Zephyr 4.4 + Hacktor Watch on macOS

This records every command used to set up this Mac (Intel x86_64, macOS 26.7) on 2026-12-10, with an explanation of each.
To repeat the setup on another machine, run the blocks in order. Lines starting with `#` are comments.

Starting point: Homebrew, git, cmake, ninja, gperf, uv, VS Code, and Podman were already installed.

The layout on this Mac (as it is now, after all the steps below):

```
~/zephyrproject/                  ← the "west workspace" (like a monorepo root)
  .venv/                          ← Python 3.13 venv: west, esptool, Zephyr scripts
  .west/config                    ← marks this folder as a west workspace
  env.sh                          ← source this in every terminal (§7)
  zephyr/                         ← Zephyr RTOS source, at tag v4.4.0 (§10)
  modules/, bootloader/           ← external repos pinned by zephyr/west.yml (hal_espressif, lvgl, ...)
  hacktor-workshop/               ← the workshop firmware (§10)
  build-hacktor/                  ← its build output
  build-hacktor-sdk101/           ← option 2 build output, made in the container (§17)
~/zephyr-toolchains/
  xtensa-espressif_esp32s3_zephyr-elf/   ← the cross-compiler (§5: SDK 0.17.4 GCC, Intel-Mac workaround)
  esp-emu-1.5.0-x86_64-unknown-linux-gnu/ ← the ESP32-S3 emulator, Linux build (§12)
Podman VM "podman-machine-default" ← a small Linux VM that runs the emulator's and option 2's containers (§13, §17)
<this repo>/vendor/Hacktor-Watch-2.0/  ← hardware repo clone: schematic + bring-up sample (gitignored)
```

(`~/zephyr-sdk-1.0.1/` was planned but never installed: SDK 1.0.1 has no Intel-Mac build, see §5.)

## Tools at a glance

| Tool | What it does (JS comparison) | Where | Use it | Check it works |
|---|---|---|---|---|
| **west** + Zephyr | Build system and CLI, like `npm` + the framework | `~/zephyrproject` | `source ~/zephyrproject/env.sh`, then `west build …` | `west --version`, `cat ~/zephyrproject/zephyr/VERSION` |
| **Cross-compiler** (GCC 12, SDK 0.17.4) | Turns C into ESP32-S3 (Xtensa) machine code, like `tsc` with another target | `~/zephyr-toolchains/xtensa-espressif_esp32s3_zephyr-elf/` | Nothing to do: `env.sh` sets `ZEPHYR_TOOLCHAIN_VARIANT` + `CROSS_COMPILE`, and `west build` uses them | `grep CMAKE_C_COMPILER: ~/zephyrproject/build-hacktor/CMakeCache.txt` |
| **esptool** | Writes firmware to the watch over USB, like `deploy` | `.venv` | `west flash -d build-hacktor --esp-device /dev/cu.usbmodemXXXX` | `esptool version` |
| **Serial console** (pyserial miniterm) | The watch's DevTools console | `.venv` | `python -m serial.tools.miniterm --dtr 0 --rts 0 PORT 115200` (exit with `Ctrl+]`) | `python -c "import serial"` |
| **VS Code C setup** | IntelliSense, formatting and build tasks for the firmware, like a `tsconfig` + npm scripts | `~/zephyrproject/hacktor-workshop/.vscode/` | `code ~/zephyrproject/hacktor-workshop`, then Cmd+Shift+B to build | hover `k_msleep` in `src/main.c` shows docs (§14) |
| **Podman VM** | A hidden Linux computer for containers, like Docker Desktop | `podman machine` | `podman machine start` after a reboot | `podman machine list` → "Currently running" |
| **Option 2 build container** (SDK 1.0.1) | Backup compiler: the workshop's official SDK in Linux, like a Docker build image | image `hacktor-zephyr:sdk-1.0.1` in the Podman VM; recipe in the skill's `container/` | `python3 -I scripts/container_build.py [--pristine]` (from the skill folder), then `west flash -d build-hacktor-sdk101 --no-rebuild …` | see §17 |
| **check_docs.py** | Checks every documented command: options exist, outputs still true, fresh install, watch commands in the emulator | skill's `scripts/` | `python3 -I scripts/check_docs.py [--levels 1,2,4]` | see §18 |
| **step.py** | Each workshop step in its own folder `hacktor-workshop/steps/step-NN`, a git repo of its own you can publish; build, flash and console with logs per step | skill's `scripts/` | `python3 -I scripts/step.py start 1`, `build 1 -p` | `python3 -I scripts/step.py status` (§23) |
| **shell_send.py** | Types commands into the watch's shell and prints the replies, without a terminal (for scripted, logged checks) | skill's `scripts/` | `python scripts/shell_send.py PORT hello` (venv `python`) | §24 step 1 |
| **logrun.py** | Runs a command (console, build, flash) and also saves its output to a file named by date, workshop step and label, like piping to `tee` but works with the interactive console | skill's `scripts/`; logs in `~/zephyrproject/logs/` | `python3 -I scripts/logrun.py console -- python -m serial.tools.miniterm …` | see §22 |
| **section.py** | Prints one section of a long Markdown file, or lists sections with word counts | skill's `scripts/` | `python3 -I scripts/section.py references/setup-log.md 15/f` | see §20 |
| **books.py** | Searches the four PDF books in `backup/` by page, like a local search engine for them | skill's `scripts/`; index in `backup/text/` | `python3 -I scripts/books.py search 'k_timer'` | see §19 |
| **esp-emu** (emulator) | Runs the firmware with no watch, like a device emulator | `~/zephyr-toolchains/esp-emu-…/`, inside the Podman VM | `python3 -I scripts/emu.py [--fake-imu 42]` (from the skill folder) | see §12 |

---

## 1. Host tools (Homebrew)

```bash
# Homebrew is the macOS package manager, like `npm i -g` but for system tools.
# dtc      = Device Tree Compiler. Zephyr uses it to check and process the devicetree (hardware description).
# wget     = downloader that some Zephyr scripts use
# ccache   = compiler cache. Rebuilds are much faster because unchanged files aren't recompiled.
# libmagic = file-type detection library, needed by a Python package in Zephyr's requirements
# xz       = decompressor for .tar.xz archives (the SDK is shipped this way)
# Already present: cmake (generates the build), ninja (runs the build), gperf (generates lookup tables for the kernel).
brew install dtc wget ccache libmagic xz
```

## 2. Python virtual environment + west

```bash
# The workspace folder. Zephyr's docs use ~/zephyrproject by convention.
mkdir -p ~/zephyrproject
cd ~/zephyrproject

# Create an isolated Python environment (like a project-local node_modules for Python tools).
# We pin Python 3.13 because the system default here is 3.15, which is so new that some
# of Zephyr's Python dependencies may not publish packages for it yet.
# `uv` is a fast Python package/venv manager (similar to pnpm compared with npm).
uv venv --python 3.13 .venv

# "Activate" the venv: puts .venv/bin first on PATH for this terminal.
# Run this in EVERY new terminal before using west.
source .venv/bin/activate

# west is Zephyr's meta-tool (fetches repos, builds, flashes), roughly npm + npx.
uv pip install west
west --version          # → v1.5.0
```

## 3. Get Zephyr 4.4 (the workspace)

```bash
# The workshop requires Zephyr 4.4, so pin to a tag instead of `main`.
# v4.4.2 is the latest bug-fix release of the 4.4 line (same features as 4.4.0, with fixes).
#   -m   = the manifest repo, which is Zephyr itself (its west.yml lists all modules)
#   --mr = the "manifest revision", i.e. the Git tag to check out
#   .    = make the current folder the workspace
west init -m https://github.com/zephyrproject-rtos/zephyr --mr v4.4.2 .

cat zephyr/VERSION      # → 4.4.2 at the time (§10 later switched to v4.4.0)
cat zephyr/SDK_VERSION  # → 1.0.1  (the compiler-SDK version this Zephyr release expects)

# Download every module listed in zephyr/west.yml at the exact pinned revisions (like `npm ci`).
#   --narrow         = fetch only the pinned revision, not every branch
#   -o=--depth=1     = shallow clone (no history), which saves gigabytes and time
west update --narrow -o=--depth=1
```

## 4. Zephyr's Python dependencies

```bash
# Python packages Zephyr's build scripts need (devicetree parsing, image tools, etc.),
# like running `npm install` from a package.json.
uv pip install -r zephyr/scripts/requirements.txt
```

## 5. The cross-compiler (⚠️ Intel Mac workaround)

Your Mac's CPU is x86, but the watch's ESP32-S3 uses an **Xtensa** CPU. A **cross-compiler**
runs on the Mac and produces Xtensa machine code, much as TypeScript compiles for a different target.

### What we tried first (this fails on Intel Macs)

```bash
# The normal route: download the SDK version named in zephyr/SDK_VERSION (1.0.1).
#   -t = install only the ESP32-S3 toolchain instead of all architectures
west sdk install -t xtensa-espressif_esp32s3_zephyr-elf
# → FATAL ERROR: GNU toolchain xtensa-espressif_esp32s3_zephyr-elf is not available.
# Reason: SDK 1.0.x no longer ships macOS x86_64 (Intel) builds, only Apple Silicon (aarch64).
# Zephyr 4.4 also only auto-detects SDK >= 1.0 (see zephyr/cmake/modules/FindHostTools.cmake).
```

On an **Apple Silicon** Mac (M1/M2/...), that command works and you can skip the workaround below.

### Workaround: use the compiler from SDK 0.17.4 as a "cross-compile" toolchain

```bash
# SDK 0.17.4 is the newest release that still has Intel-Mac builds. We only need its ESP32-S3 GCC.
mkdir -p ~/zephyr-toolchains && cd ~/zephyr-toolchains

# Download the toolchain archive and the official checksum list from the Zephyr GitHub release.
gh release download v0.17.4 -R zephyrproject-rtos/sdk-ng \
  -p 'toolchain_macos-x86_64_xtensa-espressif_esp32s3_zephyr-elf.tar.xz' -p 'sha256.sum'

# Verify the download wasn't corrupted or tampered with (compares the SHA-256 hash to the official list).
grep 'toolchain_macos-x86_64_xtensa-espressif_esp32s3' sha256.sum | shasum -a 256 -c -

# Unpack it (creates ~/zephyr-toolchains/xtensa-espressif_esp32s3_zephyr-elf/), then delete the archive.
tar xf toolchain_macos-x86_64_xtensa-espressif_esp32s3_zephyr-elf.tar.xz
rm toolchain_macos-x86_64_xtensa-espressif_esp32s3_zephyr-elf.tar.xz

# Check that it runs. → "xtensa-espressif_esp32s3_zephyr-elf-gcc (Zephyr SDK 0.17.4) 12.2.0"
./xtensa-espressif_esp32s3_zephyr-elf/bin/xtensa-espressif_esp32s3_zephyr-elf-gcc --version
```

Tell Zephyr to use it. These environment variables are like a `.env` file for the build.
They are also saved in `~/zephyrproject/env.sh` (see step 7):

```bash
# "cross-compile" = Zephyr's generic mode for "a GCC that isn't the Zephyr SDK".
export ZEPHYR_TOOLCHAIN_VARIANT=cross-compile
# The prefix that is put in front of gcc, ld, objcopy, ... to find each tool.
export CROSS_COMPILE=$HOME/zephyr-toolchains/xtensa-espressif_esp32s3_zephyr-elf/bin/xtensa-espressif_esp32s3_zephyr-elf-
```

Caveat: this is GCC 12 instead of the GCC 14 in SDK 1.0.1. Plain C app code shouldn't notice.
If you hit strange compiler errors at the workshop, mention that you're on an Intel Mac with this setup.

## 6. Espressif extras: radio blobs + flashing tool

```bash
cd ~/zephyrproject && source .venv/bin/activate

# Download Espressif's precompiled, closed-source Wi-Fi/BLE/PHY libraries ("blobs").
# They aren't in Git for licensing reasons. Without them, Wi-Fi and BLE apps won't link.
west blobs fetch hal_espressif

# `west packages pip` lists the extra Python requirements each module declares.
# `west packages pip --install` failed here ("No module named pip") because uv-created
# venvs don't include pip. So we install the Espressif module's requirements with uv instead.
# The main thing this adds is `esptool`, the program that writes firmware to the ESP32 over USB.
uv pip install -r modules/hal/espressif/zephyr/requirements.txt
esptool version         # → v5.7.0
```

## 7. One file that sets up a terminal: `~/zephyrproject/env.sh`

```bash
# Created once. It holds the venv activation, ZEPHYR_BASE and the Intel-Mac toolchain variables.
# Every new terminal (including VS Code's) needs:
source ~/zephyrproject/env.sh
```

Contents (with comments) are in the file itself. It does four things: activates `.venv`, sets
`ZEPHYR_BASE=~/zephyrproject/zephyr`, `ZEPHYR_TOOLCHAIN_VARIANT=cross-compile`, and `CROSS_COMPILE=...`.

Tip: add `source ~/zephyrproject/env.sh` to the end of `~/.zshrc` so it happens automatically.

## 8. Get and build the Hacktor Watch sample

```bash
# Clone the watch repo into this notes repo's vendor/ folder (gitignored) so the AI skill can read the code.
#   --depth 1 = latest commit only, no history
cd ~/Desktop/github/smartwatch-with-zephyr
git clone --depth 1 https://github.com/hacktorwatch/Hacktor-Watch-2.0 vendor/Hacktor-Watch-2.0
printf '\nvendor/\n' >> .gitignore

cd vendor/Hacktor-Watch-2.0/Software/Zephyr
source ~/zephyrproject/env.sh

# build.sh is the project's helper. It runs CMake to configure (board = esp32s3_devkitc/esp32s3/procpu),
# then Ninja to compile about 1,600 files: the Zephyr kernel, drivers, LVGL, picolibc, and the app.
#   --pristine = delete build/ first and start fresh (do this after changing prj.conf or the overlay
#                if something seems stuck)
# We call it with `bash` because the file isn't marked executable in the repo (./build.sh → "permission denied").
bash build.sh --pristine
```

Result on 2026-12-10: **build succeeded with 0 compiler warnings**.

```
Memory region   Used Size  Region Size  %age Used
FLASH:          458452 B   8388352 B     5.47%    ← the firmware image (build/zephyr/zephyr.bin)
iram0_0_seg:     51968 B    415492 B    12.51%    ← fast RAM for code that must run from RAM
dram0_0_seg:    151720 B    399108 B    38.01%    ← RAM for variables, stacks, and the LVGL heap
```

Expected warning (harmless): `Multiple sysroot candidates found`. It comes from the
cross-compile workaround. Zephyr builds its own C library (picolibc) from `modules/lib/picolibc`,
so it doesn't matter which sysroot CMake notices.

## 9. Flash the watch (not yet tested, since there's no watch before Saturday)

```bash
# Plug the watch in with a USB-C *data* cable, then list USB serial devices:
ls /dev/cu.usb*                  # e.g. /dev/cu.usbmodem1101

# Build, write the firmware with esptool (via `west flash -r esp32`), then open the serial console.
bash build.sh --flash --port /dev/cu.usbmodem1101

# You should see the shell prompt `hacktor:~$`. Try `device list`, `kernel thread list` (more in §15).
# Exit `screen` with: Ctrl-A then K then y.

# If flashing fails to connect: hold BOOT (GPIO0), tap reset or replug, release BOOT, and retry.
# This forces the ESP32-S3 into its built-in download mode.
```

## Daily workflow cheat sheet

```bash
source ~/zephyrproject/env.sh                       # 1. set up the terminal
cd ~/Desktop/github/smartwatch-with-zephyr/vendor/Hacktor-Watch-2.0/Software/Zephyr
bash build.sh                                       # 2. incremental build (fast after the first one)
bash build.sh --flash --port /dev/cu.usbmodemXXXX   # 3. flash + console
```

Disk used: ~7 GB in `~/zephyrproject` plus ~210 MB in `~/zephyr-toolchains`.

---

## Switching Zephyr versions (e.g. v4.4.2 ↔ v4.4.0)

**How it works:** the version is simply the Git tag checked out in `~/zephyrproject/zephyr`.
Its `west.yml` pins an exact commit of every module, the way a lockfile pins npm packages. So switching
means two steps: check out a different tag of `zephyr/`, then let `west update` move each module to the commit that tag expects.

What changes between v4.4.0 and v4.4.2 (checked with `git diff v4.4.0 v4.4.2 -- west.yml`):

- 5 modules move: `hal_adi`, **`hal_espressif`**, `hal_nxp`, `hal_stm32`, `mcuboot`. Because `hal_espressif`
  moves, the radio blobs must be fetched again.
- Unchanged: the SDK version (`SDK_VERSION` = 1.0.1 in both) and `scripts/requirements.txt`, so the toolchain and the
  Python packages stay as they are.

The `zephyr/` repo was cloned with full history by `west init`, so every tag is already on disk:
`git -C ~/zephyrproject/zephyr tag -l 'v4.4*'` → `v4.4.0 … v4.4.1 … v4.4.2`.

### Commands

```bash
source ~/zephyrproject/env.sh          # venv + ZEPHYR_BASE + toolchain variables
cd ~/zephyrproject/zephyr

# 0. Safety check: no local edits in Zephyr itself. Expect empty output.
#    If you see files, you changed Zephyr sources. Save them (git stash) before switching.
git status --porcelain

# 1. Optional: get tags released since the last fetch (only needed for a version that isn't listed yet).
git fetch origin --tags

# 2. Move Zephyr to the wanted release tag.
#    "detached HEAD" is normal here: you're on a tag, not a branch, like checking out an old commit.
git checkout v4.4.0

# 3. Check that it worked. → VERSION_MAJOR = 4 / VERSION_MINOR = 4 / PATCHLEVEL = 0
cat VERSION

# 4. Move every module to the commits this tag's west.yml asks for (same flags as the first install:
#    only the needed revision, no history).
cd ~/zephyrproject
west update --narrow -o=--depth=1

# 5. hal_espressif moved, so download the radio blobs that match its new commit.
west blobs fetch hal_espressif

# 6. Only needed if requirements.txt changed between the tags (it didn't for 4.4.0 ↔ 4.4.2). Harmless to run.
uv pip install -r zephyr/scripts/requirements.txt

# 7. Rebuild from scratch. Old build folders still point at the previous Zephyr version and must be wiped:
#    --pristine for build.sh, -p for west build.
cd ~/Desktop/github/smartwatch-with-zephyr/vendor/Hacktor-Watch-2.0/Software/Zephyr
bash build.sh --pristine
```

After flashing, the first console line confirms the version: `*** Booting Zephyr OS build v4.4.0 ***`.

**To go back**, run the same commands with the other tag (`git checkout v4.4.2`).

**Fresh install of a specific version** (instead of switching), for a new machine:
`west init -m https://github.com/zephyrproject-rtos/zephyr --mr v4.4.0 ~/zephyrproject`, then continue with `west update` in section 3 above and the sections after it.

### Troubleshooting a switch

| Symptom | Cause and fix |
|---|---|
| `error: Your local changes … would be overwritten by checkout` | You edited files in `zephyr/`. Run `git stash` and retry, then `git stash pop` later if you need the edits. |
| `west update` complains about a module with local changes | Same issue inside `modules/...`. Run `git -C modules/<path> status` to see the edits, then stash or discard them. |
| Build errors about missing Espressif `.a` files (`libnet80211.a`, `libcoexist.a`, …) | Step 5 was skipped. Run `west blobs fetch hal_espressif`. |
| CMake errors that mention the old version, or strange cached values | Step 7 wasn't pristine. Delete the build folder (`bash build.sh --pristine` or `west build -p …`). |

---

## 10. Switched to v4.4.0 and built the workshop firmware (2026-12-10)

The workshop page and the `hacktor-workshop` README both require **Zephyr v4.4.0**, so the workspace
was switched from v4.4.2 using the "Switching Zephyr versions" commands above:

```bash
source ~/zephyrproject/env.sh
cd ~/zephyrproject/zephyr
git status --porcelain              # → empty: no local edits, safe to switch
git checkout v4.4.0                 # detached HEAD at the tag
grep PATCHLEVEL VERSION             # → PATCHLEVEL = 0
cd ~/zephyrproject
west update --narrow -o=--depth=1   # modules move to the commits v4.4.0 pins (hal_espressif → b7953b8)
west blobs fetch hal_espressif      # radio blobs for that hal_espressif commit
west blobs list hal_espressif       # every line shows "A" (available): 54 blobs present
```

### Get the workshop code

```bash
cd ~/zephyrproject
# Clone next to zephyr/, where the workshop guide expects it.
git clone https://github.com/hacktorwatch/hacktor-workshop hacktor-workshop
git -C hacktor-workshop tag         # → solution step-01 … step-11
```

`local.conf` (name, watch id, Wi-Fi, MQTT broker) was **not** created yet. Without it the firmware builds
in offline mode with the radio off. On Saturday, copy `local.conf.example` → `local.conf`, fill in the
watch id from its sticker and the broker IP from the projector, then build once with `-p`.

### Build the complete firmware (`solution` tag): the full toolchain test

```bash
source ~/zephyrproject/env.sh
cd ~/zephyrproject
# Check out the tag without creating a branch, just to build it ("detached HEAD").
git -C hacktor-workshop switch --detach solution
#   -p  = pristine (clean) build
#   -b  = the board target
#   -d  = build folder (build-hacktor, as in the workshop guide)
#   last argument = the app folder
west build -p -b esp32s3_devkitc/esp32s3/procpu -d build-hacktor hacktor-workshop
```

Result: **`Successfully created ESP32-S3 image`, 0 compiler warnings.** The build reports Zephyr `v4.4.0`,
the compiler `~/zephyr-toolchains/.../xtensa-espressif_esp32s3_zephyr-elf-gcc` (SDK 0.17.4, GCC 12), and
`.config` has Wi-Fi, ESP32 Wi-Fi driver, networking, MQTT, LVGL, and MAX17048 enabled.

```
FLASH:        1080904 B  of 8 MB     12.89%
iram0_0_seg:    63288 B             15.23%
dram0_0_seg:   333176 B  of 390 KB  83.48%   ← RAM is fairly full with Wi-Fi + LVGL.
                                               Keep big buffers out of new code.
```

So the Intel-Mac workaround (SDK 0.17.4 GCC instead of SDK 1.0.1) **compiles the whole workshop firmware**.
It still needs testing on a real watch on Saturday (flash, boot, display, Wi-Fi).

### Build the starting point (`step-01` tag)

```bash
git -C hacktor-workshop switch --detach step-01
west build -p -b esp32s3_devkitc/esp32s3/procpu -d build-hacktor hacktor-workshop
# → Successfully created ESP32-S3 image, 0 warnings. FLASH 143 KB, CONFIG_HACKTOR_STEP=1,
#   and src/main.c contains "TODO 1.1: add a shell command called "hello" …"
git -C hacktor-workshop switch main    # back to the branch (main = solution)
```

### On Saturday: start your own branch

> This is the guide's way, one branch for all steps. This repo uses a folder per step instead: §23.

```bash
cd ~/zephyrproject/hacktor-workshop
git switch -c mywatch step-01                    # your branch, starting at step 1
# … solve the TODOs, then build & flash:
cd ~/zephyrproject
west build -d build-hacktor hacktor-workshop
west flash -d build-hacktor --esp-device /dev/cu.usbmodemXXXX
python -m serial.tools.miniterm --dtr 0 --rts 0 /dev/cu.usbmodemXXXX 115200   # exit: Ctrl+]
# After each step:
cd ~/zephyrproject/hacktor-workshop
git add -A && git commit -m "step 1 done"
git merge -X theirs step-02 -m "start step 2"   # bring in the next step's code and TODOs
# Fell behind? Take the official start of a step (this drops your changes):
git switch -C mywatch step-05
```

---

## 11. Extra steps from lab 01 (the official setup guide), 2026-12-10

Lab 01 ([offline copy](ocw/si/laboratoare/2026/01.md), sections 2–3) has two steps the earlier setup skipped:

```bash
source ~/zephyrproject/env.sh
cd ~/zephyrproject

# Lab 01 runs `west packages pip --install`, which installs the Python requirements of Zephyr AND of every module.
# It fails in our uv-created venv ("No module named pip"), so we ask west for the list of
# requirement files and give that list to uv instead:
west packages pip                     # prints 5 "-r <file>" lines: zephyr, hal_espressif, realtek ameba, mcuboot, nanopb
uv pip install $(west packages pip)   # installs them all (this time: pyaes, pycryptodome, pydes, sslcrypto, …)

# Register Zephyr as a CMake package in ~/.cmake/packages/, so CMake (and the VS Code Zephyr tooling)
# can find Zephyr without ZEPHYR_BASE being set, like registering a global npm link.
west zephyr-export
```

Everything else in lab 01 matches this log: venv, `west init --mr v4.4.0`, `west update`, `west blobs fetch hal_espressif`,
and the board `esp32s3_devkitc/esp32s3/procpu`. The one difference is still the SDK (§5: Intel-Mac workaround).

---

## 12. ESP32-S3 emulator (esp-emu), to try firmware without a watch (2026-12-10)

[espressif/esp-emulator](https://github.com/espressif/esp-emulator) (v1.5.0) emulates the ESP32-S3 chip itself,
so it runs the exact `zephyr.bin` you'd flash, starting from the chip's real ROM. Think of it as a browser
DevTools device emulator, but for the microcontroller.

**What works with the workshop firmware (tested):** boot log, the Zephyr shell in both directions, emulated Wi-Fi,
and fake I2C chips with preset registers. The `solution` firmware read `steps: 42` from a fake LSM6DSL.
**What doesn't:** there are no emulated parts for the GC9A01 screen, CST816 touch, DRV2605 haptics or MAX17048
gauge. The firmware logs `init failed (-14)` for them and carries on, so you can't *see* steps 2–6, 8, 9, 11.

### Install (Intel Mac: Linux build inside Podman)

esp-emu ships for Linux and Apple Silicon macOS only, not Intel macOS. It's a static Linux binary, so it runs
in any Linux container. Podman was already installed, with `podman machine` running.

```bash
cd ~/zephyr-toolchains
# Download the Linux x86_64 release and Espressif's checksum list from GitHub.
gh release download v1.5.0 -R espressif/esp-emulator -p 'esp-emu-1.5.0-x86_64-unknown-linux-gnu.tar.gz'
gh release download v1.5.0 -R espressif/esp-emulator -p SHA256SUMS -O esp-emu-SHA256SUMS
# Verify the download (→ "OK"), unpack it, then delete the archive.
grep x86_64-unknown-linux esp-emu-SHA256SUMS | shasum -a 256 -c -
tar xzf esp-emu-1.5.0-x86_64-unknown-linux-gnu.tar.gz && rm esp-emu-1.5.0-x86_64-unknown-linux-gnu.tar.gz
# → ~/zephyr-toolchains/esp-emu-1.5.0-x86_64-unknown-linux-gnu/esp-emu  (21 MB)
```

On an **Apple Silicon** Mac or on Linux, use the official installer instead and run `esp-emu` directly:
`curl -fsSL https://raw.githubusercontent.com/espressif/esp-emulator/main/install.sh | sh`.

### Run it: `scripts/emu.py`

The helper does three things:
1. Pads `build-hacktor/zephyr/zephyr.bin` with `0xFF` to a 2 MiB flash image (`emu-flash.bin`, in the build folder).
   Zephyr's ESP32-S3 "simple boot" image belongs at flash offset 0, and esp-emu wants a whole flash image.
2. Starts a `debian:stable-slim` container named `hacktor-emu`, with the emulator folder and the image mounted read-only.
3. Runs `esp-emu --chip esp32s3 --console auto --net user,net=10.0.2.0/24` on the image.

```bash
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor

python3 -I scripts/emu.py                 # interactive: type shell commands (hello, app, kernel version …)
python3 -I scripts/emu.py --fake-imu 42   # + fake LSM6DSL on I2C1 0x6a: WHO_AM_I=0x6A, steps=42 (step 7)

# Scripted run (how the AI checks things): type "app" once the boot finishes, stop after 75 s.
python3 -I scripts/emu.py --fake-imu 42 --seconds 75 -- --inject-on 'radio stays off' --inject 'app\r'

podman stop hacktor-emu                   # if it ever keeps running
```

### Lessons from testing

| Problem | Cause, and what the helper does about it |
|---|---|
| Output stopped right before the first shell prompt | `--console usb-jtag` stalls with Zephyr's USB console. `--console auto` works. |
| `--timeout 25s` and Ctrl-C-style signals sent by a script didn't stop it | `--timeout` didn't end the runs, and the emulator ignores SIGINT when it isn't attached to a terminal. The helper uses `podman run --timeout` for scripted runs, and a fixed container name so `podman stop hacktor-emu` always works. Interactive Ctrl-C is the documented way to quit. |
| The text sent with `--inject` was lost | The `hacktor:~$` prompt appears before the shell is ready. Trigger on a later boot line such as `radio stays off` (solution) or `Owner:` (step-01). |
| `SHA-256 comparison failed … Attempting to boot anyway` | Harmless. Simple boot images carry no appended hash. |
| `imu: LSM6DSL ready (WHO_AM_I 0xff)` even with the fake chip | Not the emulator. `hacktor-workshop/src/imu.c` checks `WHO_AM_I` correctly (line 98), but then reuses the variable to read `WAKE_UP_SRC` (line 120) and prints *that* (line 122). The label is wrong; the check passed. |

---

## 13. The Podman VM (runs the emulator's and the backup build's containers)

**Why there's a VM:** containers need a Linux kernel, and macOS doesn't have one. So Podman runs a small Linux
virtual machine, the "Podman machine". Every `podman run` happens inside it. Docker Desktop works the same way.
The emulator (§12) is a Linux program, so it runs in a container in this VM. So does the backup build
environment with the official SDK 1.0.1 (§17).

State on 2026-12-10 (it was created before this setup, about 9 months ago):

| | |
|---|---|
| Name | `podman-machine-default` (the default, so commands don't need the name) |
| Type | `applehv`, Apple's built-in Hypervisor framework |
| Resources | 6 CPUs, **6 GiB RAM** (raised from 2 GiB on 2026-12-11 for Zephyr builds, §17), 100 GiB disk max. The disk file grows as needed: 16 GB on the Mac after §17 |
| Podman version | 5.7.1 |
| Starts automatically? | **No.** After every reboot, run `podman machine start` before using the emulator or §17 |
| Shared folders | Your home folder and `/private` are visible inside it, so `emu.py` can mount `~/zephyr-toolchains/…` and your build folder |
| Container images | `docker.io/library/debian:stable-slim` (81 MB) for the emulator: any Linux image would do, since esp-emu is a static binary. `localhost/hacktor-zephyr:sdk-1.0.1` (9.1 GB, §17) for backup builds |

```bash
podman machine list            # is it running? → "Currently running"
podman machine start           # start it (after a reboot)
podman machine stop            # stop it when you're done (frees the 6 GiB RAM it can use)
podman machine set --memory 6144   # change its RAM (VM must be stopped; 6144 MiB = 6 GiB)

podman ps                      # containers running right now. hacktor-emu = the emulator, hacktor-build = §17
podman stop hacktor-emu        # stop the emulator if it keeps running

podman images                  # downloaded images (debian:stable-slim, ci-base, hacktor-zephyr)
podman system df               # how much disk the images use inside the VM
podman machine ssh sudo fstrim -av   # give deleted space back to the Mac: the VM's disk file only grows otherwise
                                     # (2026-12-11, after §18's level 3: 24 GB → 13 GB)
podman pull docker.io/library/debian:stable-slim   # refresh that image (optional)
```

`emu.py` checks the VM state first. If the VM is stopped, it prints `the Podman VM is not running … Start it with:
podman machine start` instead of a raw Podman error.

**Backup build environment:** set up on 2026-12-11, see §17. It's option 2, only for when the Intel-Mac compiler
(option 1, §5) misbehaves.

**Setting it up from scratch on another Mac:**

```bash
brew install podman
podman machine init      # create the VM (downloads a Linux image, once)
podman machine start
```

---

## 14. VS Code for C: IntelliSense, formatting, build tasks (2026-12-10)

Already installed: Apple clang 21 + `make` + `lldb` (plain C practice on the Mac: `cc hello.c && ./a.out`),
LLVM `clangd` / `clang-format` / `clang-tidy` (Homebrew), and the VS Code extensions Microsoft C/C++
(`ms-vscode.cpptools` pack), CMake Tools, clang-format (xaver), Serial Monitor (eclipse-cdt).
The cross-compiler also ships `xtensa-…-gdb`, but debugging the real watch would also need Espressif's OpenOCD
(not installed; the workshop uses `printk` and the shell instead).

What was missing: telling VS Code where Zephyr's headers and flags are. Without that, `#include <zephyr/kernel.h>`
gets red squiggles and go-to-definition doesn't work. Created `~/zephyrproject/hacktor-workshop/.vscode/`
(that repo's `.gitignore` already ignores `.vscode/`, so it never shows up in `git status` or your commits):

| File | What it does |
|---|---|
| `c_cpp_properties.json` | Points IntelliSense at `../build-hacktor/compile_commands.json`, the list of exact compiler flags Zephyr writes on every build (like a `tsconfig.json` generated by the build). Also the cross-compiler path, C17, and fallback include paths (Zephyr, LVGL, generated `autoconf.h`) for files not built yet. |
| `settings.json` | Turns off the STM32Cube clangd extension *for this folder only* (it would duplicate errors); stops CMake Tools from trying to configure the project (west does that); formatting with Zephyr's `.clang-format` **only on demand** (Shift+Alt+F), not on save, so `git merge -X theirs step-NN` stays clean; tabs = 8, ruler at 100 (Zephyr style); `*.conf` shown as key=value; **every new VS Code terminal loads `env.sh` automatically**. |
| `tasks.json` | Cmd+Shift+B = `west build`. Also via *Tasks: Run Task*: build (pristine), flash, console, list USB serial ports. Flash and console ask for the port (default `/dev/cu.usbmodem1101`). Build errors show in the Problems panel and are clickable. |

```bash
code ~/zephyrproject/hacktor-workshop   # open the workshop firmware in VS Code (open THIS folder, not ~/zephyrproject)
```

Then: build once (Cmd+Shift+B) so `compile_commands.json` matches the current step, and IntelliSense follows.
Check it works: open `src/main.c`, hover `k_msleep` → shows its documentation; Cmd+click `printk` → opens Zephyr's header.

Tested: all paths in the config exist, the JSON parses, the terminal profile loads the venv and cross-compiler,
and `clang-format --style=file:zephyr/.clang-format` runs on `src/main.c`. Opening VS Code itself wasn't tested here.

---

## 15. First time you plug in the watch: what is it, and what is it doing? (written 2026-12-10; a, b and the backup done on the watch 2026-12-12, see g)

Three layers, from "works with any firmware" to "needs the workshop firmware". Do them in this order on Saturday,
**before** the first `west flash`. Every command assumes `source ~/zephyrproject/env.sh` and a USB-C *data* cable.

### a) Find the port (macOS side)

```bash
ls /dev/cu.usbmodem*        # e.g. /dev/cu.usbmodem1101. Nothing? Try another cable: charge-only cables show nothing.
                            # Still nothing, or flashing fails: BOOT + RESET recovery in hardware.md → USB.
# The ESP32-S3 talks USB by itself (no USB-serial chip). macOS lists it as "USB JTAG/serial debug unit",
# vendor ID 0x303a (Espressif):
system_profiler SPUSBDataType | grep -A6 -i "jtag"
```

### b) Ask the chip (esptool, works whatever firmware is on it)

esptool talks to the ROM bootloader built into the chip, so it doesn't matter what firmware is installed.
It resets the watch into download mode, so the running firmware stops until the next reset.

```bash
PORT=/dev/cu.usbmodem1101
esptool --port $PORT chip-id             # chip type + revision, features, crystal, MAC (the S3 has no separate chip ID:
                                         # esptool warns "ESP32-S3 has no chip ID" and prints the MAC instead)
esptool --port $PORT flash-id            # flash chip maker/device ID and detected flash size
esptool --port $PORT get-security-info   # secure boot / flash encryption: should be off on a dev watch

# Back up the firmware the watch came with, so you can always put it back (takes a few minutes).
# backup/ is gitignored. "ALL" = the whole flash, whatever its size.
esptool --port $PORT read-flash 0 ALL ~/Desktop/github/smartwatch-with-zephyr/backup/factory-firmware.bin
# Restore later with:  esptool --port $PORT write-flash 0 backup/factory-firmware.bin
```

If esptool can't connect: hold BOOT, tap reset (or replug), release BOOT, retry (same as §9).

### c) Watch what it prints (serial console = the watch's DevTools console)

```bash
python -m serial.tools.miniterm --dtr 0 --rts 0 $PORT 115200     # exit with Ctrl+]
# --dtr 0 --rts 0: don't reset the watch when the console connects.
# Also in VS Code: Tasks: Run Task → console.
```

What you'll see after a reset, in order:
1. **ROM bootloader lines** (`ESP-ROM:esp32s3-…`, `boot:0x…`, flash mode). An `Invalid image block, can't boot`
   here means a flash-mode problem (the workshop `prj.conf` sets DOUT for this reason).
2. `*** Booting Zephyr OS build v4.4.0 ***`: proof that your toolchain's firmware runs.
3. The app's `printk` lines: `Hacktor Watch, step N. Owner: …`, `imu: LSM6DSL ready …`, and on failure
   lines like `display: panel init failed: -5` (the number is a negative errno: -5 = EIO, the chip didn't answer;
   -19 = ENODEV, the driver isn't there).

The firmware the watch ships with may print different things, or nothing; that's fine, b) already told you what it is.

### d) Ask the firmware (Zephyr shell, once the workshop firmware is flashed)

The workshop `prj.conf` enables a shell (prompt `hacktor:~$`) with hardware tools. Press **Tab** to complete
commands and device names; `help` lists everything. Device names are the devicetree node names
(`i2c@60027000`, `gpio@60004000`), not the labels `i2c1` / `gpio0`; `device list` shows them.

| Command | What it tells you |
|---|---|
| `device list` | Every driver and whether it started: display, touch, IMU, fuel gauge, haptics, buses |
| `i2c scan i2c@60027000` | Which addresses answer on the watch's I2C bus (`i2c1`, the only one enabled). Expected from `app.overlay`: `0x15` touch (CST816; may only answer right after a touch, because it sleeps), `0x36` fuel gauge (MAX17048), `0x5a` haptics (DRV2605), `0x6a` IMU (LSM6DSL). This checks the real hardware, not the config. |
| `i2c read_byte i2c@60027000 0x6a 0x0f` | One register: the IMU's WHO_AM_I, should be `0x6a` |
| `gpio get gpio@60004000 21` | The charger status pin (low while charging) |
| `kernel thread list`, `kernel thread stacks` | What's running, and how much of each stack is really used |
| `kernel uptime`, `kernel version` | Time since boot, Zephyr version. (`kernel heap` needs `CONFIG_SYS_HEAP_RUNTIME_STATS=y` and `kernel reboot` needs `CONFIG_REBOOT=y`; neither is in the workshop `prj.conf`. Type `kernel` + Tab to see what is) |
| `wifi scan`, `wifi status`, `net iface` | Network state (steps 10–11) |
| `hello`, `buzz 1` | The workshop's own commands (step 1 shell, step 9 vibration motor) |

Some of these only exist from the step that enables the matching driver; with `step-01` the I2C bus isn't
compiled in yet (checked: the `step-01` build has no `i2c@60027000` device). The `solution` build has all of them.

### e) The hardware config itself is on the laptop, not discovered

Zephyr doesn't detect hardware at runtime: the devicetree describes it and is compiled into the firmware.
The full merged result (board + `app.overlay`), with a comment on every line saying which file set it:

```bash
less ~/zephyrproject/build-hacktor/zephyr/zephyr.dts   # buses, pins, chip addresses the firmware expects
grep -E "^CONFIG_" ~/zephyrproject/build-hacktor/zephyr/.config | less   # every Kconfig option that was turned on
```

`device list` and `i2c scan` on the watch then show whether the real hardware matches that file.

### f) When it crashes: reading a fatal error (tested in the emulator, 2026-12-11)

The ESP32-S3 has two **Xtensa LX7** cores, not Arm cores. The workshop firmware uses only the first one: the board target
ends in `/procpu`, and the build has `CONFIG_MP_MAX_NUM_CPUS=1`. When code does something the CPU refuses (writing
through a NULL pointer, an unaligned access, an illegal instruction), Zephyr prints a fatal error on the serial console.
It's the watch's equivalent of a JavaScript stack trace, but with addresses instead of file names.

Example, from a 12-line test app (`write_to(NULL)` stores `42` through a NULL pointer) built for the watch's
board and run in esp-emu:

```text
about to crash
 ** FATAL EXCEPTION
 ** CPU 0 EXCCAUSE 29 (store prohibited)
 **  PC 0x42000399 VADDR 0
 **  PS 0x60420
 **  A0 0x80376304  SP 0x3fc900f0  A2 0x3fc911f8  A3 0x3fc913bc
 ...
```

| Line | Meaning |
|---|---|
| `EXCCAUSE 29 (store prohibited)` | Why: the CPU's exception cause, in words. Others you may meet: `28 (load prohibited)` = reading through a bad pointer, `9 (load/store alignment)`, `6 (divide by zero)`, `0 (illegal instruction)` |
| `PC 0x42000399` | Where: the address of the instruction that failed. `0x42…` is code in flash |
| `VADDR 0` | The memory address the instruction tried to use: `0` = a NULL pointer |
| `A0`…`A15`, `SP`, `PS` | The CPU registers at that moment. Rarely needed |

Turn `PC` into a file and line with the cross-compiler's `addr2line`, using the `zephyr.elf` **of the build you
flashed** (another build has other addresses). `-f` adds the function name, `-i` the functions it was inlined into:

```bash
source ~/zephyrproject/env.sh
${CROSS_COMPILE}addr2line -e ~/zephyrproject/build-hacktor/zephyr/zephyr.elf -f -p -i 0x42000399
# test app → write_to at …/src/main.c:5
#             (inlined by) main at …/src/main.c:11
```

(Option 2 builds: `-e ~/zephyrproject/build-hacktor-sdk101/zephyr/zephyr.elf`. The address above is from the test app,
so against `build-hacktor` it would point somewhere unrelated.)

**From the Arm books** (`arm-debugging`, `armv8-reversing`, see §19), what applies here and what doesn't (the full
comparison, with register windows and instruction tables: [arm-vs-xtensa.md](arm-vs-xtensa.md)):

| Carries over to the watch | Arm-only, doesn't apply |
|---|---|
| Breakpoints, stepping, the call stack, debug symbols in `zephyr.elf` | Cortex-M HardFault and its fault registers (CFSR, HFSR): here it's `EXCCAUSE` + `PC` |
| `printf` debugging (here `printk`, the console and the shell) | SWD, J-Link, Ozone: the ESP32-S3 debugs over JTAG, built into the same USB-C port |
| Watchdogs, RTOS pitfalls (stack overflow, priorities), memory bugs | Arm and Thumb instructions: the disassembly here is Xtensa |
| The ELF format, `readelf`/`objdump`/`addr2line` (use the `xtensa-…-` versions) | ITM/ETM hardware tracing, TrustZone |

### g) Done on the real watch, 2026-12-12: found it, identified it, backed it up

The first time the watch was plugged in (the USB-C data cable from the README, straight into the Mac). Commands in the
order they were run, from the skill folder after `source ~/zephyrproject/env.sh`; each esptool run went through
`scripts/logrun.py` (§22), so the full output is in `~/zephyrproject/logs/2026-12-12_*_{security,backup,verify}.log`.

**1. Is it there?** One new serial port, and macOS sees an Espressif USB device (vendor id 0x303A = 12346):

```bash
ls /dev/cu.usbmodem*                                             # → /dev/cu.usbmodem14201
ioreg -p IOUSB -l -w0 | grep -i '"USB Product Name"\|idVendor'   # "USB JTAG_serial debug unit", idVendor 12346
```

The number in the port name depends on which USB-C socket you use; this one was `14201`, not the `1101` in b).

**2. What is it?** (read-only; each command resets the watch once at the end)

```bash
PORT=/dev/cu.usbmodem14201
esptool --port $PORT chip-id
esptool --port $PORT flash-id
python3 -I scripts/logrun.py security -- esptool --port $PORT get-security-info
```

| | This watch |
|---|---|
| Chip | ESP32-S3 (QFN56), revision v0.2, dual core + LP core, 240 MHz, Wi-Fi + BT 5 (LE) |
| Flash | 8 MB inside the chip package, GigaDevice (manufacturer `c8`, device `4017`) |
| Crystal | 40 MHz |
| USB mode | USB-Serial/JTAG (the chip's own USB, no USB-to-serial adapter chip) |
| Security | Secure Boot disabled, Flash Encryption disabled, all key blocks empty: anything can be flashed |
| MAC | printed by `chip-id` (kept out of this public file) |

**3. Back up what it came with**, then check the copy against the watch:

```bash
python3 -I scripts/logrun.py backup -- esptool --port $PORT read-flash 0 ALL ~/Desktop/github/smartwatch-with-zephyr/backup/factory-firmware.bin
python3 -I scripts/logrun.py verify -- esptool --port $PORT verify-flash 0 ~/Desktop/github/smartwatch-with-zephyr/backup/factory-firmware.bin
shasum -a 256 ~/Desktop/github/smartwatch-with-zephyr/backup/factory-firmware.bin
```

- `read-flash` read 8,388,608 bytes (the whole 8 MB) in 39 seconds, about 1.7 Mbit/s.
- `verify-flash`: "Verification successful (digest matched)".
- SHA-256 `20a3e6aa7e0674b933bc1b7d35607abfc12b0a726115465b0502df146acb694a`: if the file ever changes, this won't match.
- `backup/` is gitignored, so the file stays on this Mac. Copy it somewhere else too if you want a second copy.

**4. What was on it?** `esptool image-info` and `strings` on the backup: an ESP32-S3 image (DIO, 80 MHz) built with
**Zephyr v4.4.0** ("*** Booting Zephyr OS build v4.4.0 ***"), with `hacktor-%s` and "Publish: Hello from Hacktor"
strings and Wi-Fi driver messages, so a Hacktor firmware the organisers flashed. About 4 MB of the 8 MB is used.

```bash
esptool image-info backup/factory-firmware.bin
strings -n 8 backup/factory-firmware.bin | grep -i -m12 "zephyr\|hacktor"
```

To put it back at any time: `esptool --port $PORT write-flash 0 backup/factory-firmware.bin` (asks first in Claude
Code, see `.claude/settings.json`). Next: the serial console (c) to see what this firmware prints.

---

## 16. Compared with the MCU on Eclipse workspace cheat sheet (2026-12-10)

Source: Erich Styger, [*Zephyr RTOS Workspace Setup Cheat Sheet*](https://mcuoneclipse.com/2026/11/13/zephyr-rtos-workspace-setup-cheat-sheet-west-sdk-python-build-tools/)
(2026-11-13, Ubuntu, NXP boards, Zephyr 4.5). It describes the same workspace flow as this log. Nothing in it had to change here;
these are the parts that add something.

### Same steps, our version

| Article (Ubuntu) | This Mac | Section |
|---|---|---|
| `apt install cmake ninja-build gperf ccache device-tree-compiler …` | `brew install dtc wget ccache libmagic xz` (rest already installed) | §1 |
| `python3 -m venv .venv` + `pip install --upgrade pip` + `pip install west` | `uv venv --python 3.13 .venv` + `uv pip install west` (uv venvs have no pip, so the "upgrade pip" advice doesn't apply) | §2 |
| `west init` (latest `main`) | `west init … --mr v4.4.x`: pinned, because the workshop needs 4.4 | §3, §10 |
| `west update` | `west update --narrow -o=--depth=1` (no Git history: smaller, faster) | §3 |
| `west packages pip --install` | `uv pip install $(west packages pip)` (same list, without pip) | §11 |
| `west zephyr-export` | same | §11 |
| `west sdk install` | **Doesn't work on this Intel Mac**: SDK 0.17.4 GCC through `cross-compile` instead | §5 |
| (not in the article) | `west blobs fetch hal_espressif`: ESP32 radio libraries | §6 |
| apps in an `apps/` folder inside the workspace | `hacktor-workshop/` sits inside the workspace too, next to `zephyr/` | §10 |

**Zephyr 4.5 is out** (the article uses it). Stay on 4.4.0 until after the workshop: the workshop code and guide are written for 4.4.

### Minimum host tool versions (from Zephyr 4.4's getting-started guide)

```bash
cmake --version    # → 4.4.4   (Zephyr 4.4 needs ≥ 3.20.5; the article lists ≥ 3.28 for Zephyr 4.5)
python --version   # → 3.13.18 (needs ≥ 3.12; run inside the venv)
dtc --version      # → 1.8.1   (needs ≥ 1.4.6)
```

### Looking inside the workspace

```bash
cd ~/zephyrproject
cat .west/config   # the workspace settings: manifest = zephyr/west.yml, base = zephyr.
                   # .west/ is what makes this folder a workspace, like the folder holding package.json.
west list          # every project: name, path, pinned commit, URL (68 rows: zephyr + 67 modules). Like `npm ls --depth 0`.
du -sh zephyr modules   # → 1.4G zephyr, 5.0G modules (2026-12-11; most of the ~7 GB)
```

### Optional: download fewer modules (project filter). Not applied here

`west update` downloads all 67 modules (5 GB), most of them HALs for other chip makers. A project filter in
`.west/config` tells west to fetch only some:

```bash
# Syntax: "-.*" = drop everything, then "+name" = keep that module (names as `west list` prints them).
west config manifest.project-filter -- '-.*,+hal_espressif,+lvgl,+picolibc,+mbedtls'
west update
```

Why it isn't applied: the workspace already works and has the modules, and `west update` doesn't delete modules
that are already downloaded, so a filter now would save nothing. For a **fresh** workspace on a small disk it's
worth trying, but the list above is a guess, not tested. The `step-01` build reads mostly `hal_espressif` and
`picolibc` (counted from `build-hacktor/build.ninja`); later steps add `lvgl` (screen) and the network stack,
which may pull in `mbedtls` or other crypto modules. Check a filtered workspace by building the `solution` tag
(§10) before relying on it. Undo with `west config -d manifest.project-filter`, then `west update`.

### Optional: the whole setup as one block

The article keeps a `setup.sh` in the workspace. This is the same idea for this Intel Mac, collected from §1–§11.
**It wasn't run as one script** (each part was run and checked separately, in its section); use it as a checklist.

```bash
brew install dtc wget ccache libmagic xz                                   # §1
mkdir -p ~/zephyrproject && cd ~/zephyrproject                             # §2
uv venv --python 3.13 .venv && source .venv/bin/activate
uv pip install west
west init -m https://github.com/zephyrproject-rtos/zephyr --mr v4.4.0 .    # §3, §10
west update --narrow -o=--depth=1
uv pip install $(west packages pip)                                        # §4, §6, §11
west zephyr-export
west blobs fetch hal_espressif                                             # §6
# §5: download + verify the SDK 0.17.4 ESP32-S3 GCC into ~/zephyr-toolchains (commands in §5)
# §7: create ~/zephyrproject/env.sh (venv + ZEPHYR_BASE + ZEPHYR_TOOLCHAIN_VARIANT + CROSS_COMPILE)
source ~/zephyrproject/env.sh
cd ~/zephyrproject                                                         # back from §5's ~/zephyr-toolchains
git clone https://github.com/hacktorwatch/hacktor-workshop                 # §10
west build -p -b esp32s3_devkitc/esp32s3/procpu -d build-hacktor hacktor-workshop
```

The article also mentions NXP's MCUXpresso Installer (a GUI that sets all this up). It's NXP-specific; not relevant here.

---

## 17. Option 2: build with the official SDK 1.0.1 in a container (backup, set up 2026-12-11)

**Option 1 stays the normal way:** `west build` on the Mac with the SDK 0.17.4 GCC 12 (§5, §10). Use this
option 2 only if option 1 misbehaves: a compiler error others at the workshop don't get, or firmware that
behaves differently from the organisers' builds. Option 2 runs the same `west build` inside a Linux container
with **SDK 1.0.1 (GCC 14.3)**, the exact compiler the workshop asks for, which has no Intel-Mac build.

How it fits together:

```
Mac                                        Podman VM (Linux, §13)
~/zephyrproject/  ── shared folder ──────▶ container "hacktor-build" from image hacktor-zephyr:sdk-1.0.1
  zephyr/, modules/, hacktor-workshop/       west + CMake + Ninja + Python (from Zephyr's ci-base image)
  build-hacktor-sdk101/  ◀── build output ── + SDK 1.0.1 ESP32-S3 compiler only
west flash (on the Mac, over USB)          (no USB in here: macOS can't pass USB to a container)
```

- **Same workspace:** the container uses your `~/zephyrproject` (same Zephyr, modules, blobs, your `mywatch`
  branch), mounted at the **same path** as on the Mac. So the paths written into the build folder are valid on the Mac,
  and the normal `west flash` works there.
- **Own build folder:** `build-hacktor-sdk101`, never mixed with option 1's `build-hacktor` (different compiler).
- **Works offline:** once the image exists, a build needs no internet. The helper script runs the container with
  `--network none` to prove it.
- **Tested 2026-12-11** (with the `solution` code, from a clean build): 1043 build steps, **0 warnings**, 8 min 12 s
  (Linux in a VM, files shared from macOS, so slower than native), same memory use as option 1 (`dram0` 83.14%),
  `zephyr.bin` 1,081,176 bytes. A second build with nothing changed took 4 s. Not yet flashed to a watch.

### Why a custom image, not Zephyr's full one

Zephyr publishes ready images ([zephyrproject-rtos/docker-image](https://github.com/zephyrproject-rtos/docker-image), release v0.30.0 of 2026-11-09 ships SDK 1.0.1):

| Image | Download (compressed) | What's in it |
|---|---|---|
| `ghcr.io/zephyrproject-rtos/ci` | 7.7 GB | ci-base + SDK 1.0.1 with the compilers for **every** architecture |
| `ghcr.io/zephyrproject-rtos/zephyr-build` | 7.8 GB | ci + developer extras (VNC for display samples, …) |
| `ghcr.io/zephyrproject-rtos/ci-base` | 2.8 GB | Ubuntu 24.04, west 1.5, CMake 3.28, Ninja, dtc, Python 3.12 venv with Zephyr's and Espressif's packages (esptool 5.6) |

The Mac had 44 GB free, so the image here is **ci-base + only the ESP32-S3 compiler** from SDK 1.0.1 (120 MB of
downloads). Recipe: [`container/Containerfile`](../container/Containerfile) in the skill folder (commented). It downloads
`zephyr-sdk-1.0.1_linux-x86_64_minimal.tar.xz` and `toolchain_gnu_linux-x86_64_xtensa-espressif_esp32s3_zephyr-elf.tar.xz`,
checks both against the release's `sha256.sum`, unpacks them and registers the SDK with CMake (`setup.sh -c`).

Disk: the image is 9.1 GB inside the VM (8.8 GB of it is ci-base). The VM's disk file on the Mac grew to 16 GB;
free space on the Mac went from 44 GB to 28 GB.

### Set it up (done once, needs internet, ~10 min)

```bash
# 1. The VM needs more RAM for Zephyr builds than for the emulator (2 GiB was the old value).
#    Changing it needs the VM stopped. The Mac has 16 GB, so 6 GiB leaves plenty.
podman machine stop
podman machine set --memory 6144
podman machine start
podman machine inspect --format '{{.State}} {{.Resources.CPUs}} cpus {{.Resources.Memory}} MiB'   # → running 6 cpus 6144 MiB

# 2. Download Zephyr's base image (2.8 GB compressed → 8.8 GB; took 6 min here).
podman pull ghcr.io/zephyrproject-rtos/ci-base:v0.30.0

# 3. Build our image on top (downloads + verifies the SDK 1.0.1 pieces; 30 s here).
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor/container
podman build -t hacktor-zephyr:sdk-1.0.1 .
# (Podman prints "SHELL is not supported for OCI image format": harmless, the recipe uses plain sh.)

# 4. Check the compiler inside. → "xtensa-espressif_esp32s3_zephyr-elf-gcc (Zephyr SDK 1.0.1) 14.3.0"
podman run --rm hacktor-zephyr:sdk-1.0.1 bash -c \
  '$ZEPHYR_SDK_INSTALL_DIR/gnu/xtensa-espressif_esp32s3_zephyr-elf/bin/xtensa-espressif_esp32s3_zephyr-elf-gcc --version | head -1'
```

### Use it: build

With the helper script (from the skill folder; it checks the VM and the image first and says how to fix them):

```bash
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/container_build.py               # incremental build of ~/zephyrproject/hacktor-workshop
python3 -I scripts/container_build.py --pristine    # clean build: after prj.conf / overlay / local.conf changes,
                                                    # or the first time
python3 -I scripts/container_build.py -- -t ram_report   # extra `west build` options go after --
```

The same thing by hand (what the script runs):

```bash
cd ~/zephyrproject
podman run --rm -it --init --name hacktor-build --network none \
  -v "$HOME/zephyrproject:$HOME/zephyrproject" -w "$HOME/zephyrproject" \
  localhost/hacktor-zephyr:sdk-1.0.1 \
  west build -b esp32s3_devkitc/esp32s3/procpu -d build-hacktor-sdk101 -p always hacktor-workshop
#   --rm             = delete the container when the build ends (the image stays)
#   -it --init       = Ctrl-C reaches the build and stops it
#   --network none   = no internet inside: proves the build works offline
#   -v A:A -w A      = share ~/zephyrproject at the same path, and start there
#   -p always        = pristine; leave it out for an incremental build
```

### Use it: flash and console (on the Mac, as with option 1)

```bash
source ~/zephyrproject/env.sh && cd ~/zephyrproject
west flash -d build-hacktor-sdk101 --no-rebuild --esp-device /dev/cu.usbmodemXXXX
#   --no-rebuild = don't let west re-run the build on the Mac first: this build folder belongs to the
#                  container's compiler, and the Mac can't run it
python -m serial.tools.miniterm --dtr 0 --rts 0 /dev/cu.usbmodemXXXX 115200    # console, exit with Ctrl+]
```

Tested up to the USB port (no watch yet): with a made-up port name, `west flash` stops at "Could not open
/dev/cu.nonexistent", after building this esptool command, which also works on its own:

```bash
esptool --port /dev/cu.usbmodemXXXX --baud 921600 --before default-reset --after hard-reset \
  write-flash -u --flash-mode dout --flash-freq 80m --flash-size 8MB 0x0 build-hacktor-sdk101/zephyr/zephyr.bin
```

### When you're done, and cleaning up

```bash
podman machine stop                       # frees the VM's RAM; start it again before the next container build
# Remove option 2 completely (frees ~9 GB inside the VM):
podman rmi localhost/hacktor-zephyr:sdk-1.0.1 ghcr.io/zephyrproject-rtos/ci-base:v0.30.0
rm -rf ~/zephyrproject/build-hacktor-sdk101
podman machine ssh sudo fstrim -av   # the VM's disk file on the Mac doesn't shrink by itself: this gives the space back
```

### Limits

- **No editing inside the container**, and no VS Code Dev Container: you edit on the Mac as usual (§14);
  only the build runs in the container. That's why the MCU on Eclipse "offline Dev Container with preinstalled
  VS Code extensions" approach isn't needed here: the extensions are already installed in VS Code on the Mac.
- **IntelliSense** keeps using option 1's `build-hacktor/compile_commands.json`. That's fine for reading code;
  the container build's own file lists Linux compiler paths the Mac can't run.
- **VS Code tasks** (Cmd+Shift+B) still run option 1. Use the script in a terminal for option 2.
- After a reboot: `podman machine start` first, or the script stops with "the Podman VM is not running".

---

## 18. Checking that the documented commands are right: `scripts/check_docs.py` (2026-12-11)

The docs hold ~180 command lines. `check_docs.py` reads every ```` ```bash ```` block in `README.md`, `SKILL.md` and
`references/*.md` (so it follows the docs when they change) and checks them at four levels. Run it after
editing any doc. From the skill folder:

```bash
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/check_docs.py                  # levels 1 + 2: ~30 s, no VM needed
python3 -I scripts/check_docs.py --levels 1,2,4   # + the emulator: ~4 min, needs `podman machine start`
python3 -I scripts/check_docs.py --levels all     # + the fresh install: needs the VM and internet, ~15 min
python3 -I scripts/check_docs.py -v               # also list what passed, with the replies
```

It prints `FAIL` / `WARN` / `MANUAL` lines with `file:line`, then a summary. Exit code 1 if anything failed.

| Level | What it does | Catches |
|---|---|---|
| **1 static** | For each command: the program exists (with `env.sh` loaded); each subcommand and option is real, asked from the tool's own help (`west flash -d DIR --no-rebuild -H` for runner options like `--esp-device`); `bash -n` syntax; Python scripts answer `-h` and know the options used; relative links in the Markdown point to files | Typos and invented options: `esptool chipid`, `uv pip instal`, `podman machine sett`, `git status --porcelian`, `west flash --esp-devce`, a renamed script |
| **2 outputs** | Lines that say what they print (`west --version  # → v1.5.0`) are **run**, if they're on a read-only list (`--version`, `cat`, `grep`, `du`, `west list`, `git status/tag/describe`, `podman machine inspect`…), and the output compared | Docs that went stale: versions, sizes, VM settings |
| **3 fresh install** | Replays the §16 "whole setup as one block" in a new Ubuntu 24.04 container: `uv venv`, `west init`, `west update`, Python packages, blobs, the §5 compiler (Linux build of the same SDK 0.17.4 GCC, checksum-verified the same way), the real `env.sh`, `git clone`, `west build` | Steps missing or in the wrong order; dead URLs; changed checksums |
| **4 emulator** | (a) Boots the `solution` firmware in esp-emu with **fake I2C chips** at the watch's addresses, each answering the chip ID its driver checks (touch 0x15, fuel gauge 0x36, haptics 0x5a, IMU 0x6a), then **types every watch-shell command** the docs mention and checks the reply. (b) Starts esp-emu in **download mode** (`--strap-mode 0x04 --uart-tcp`) and runs every documented `esptool --port …` and `west flash --esp-device …` command, with the USB port swapped for `socket://127.0.0.1:5555` | Shell commands that don't exist in this firmware; wrong device names; `i2c scan` missing a chip; esptool / flash commands with wrong options or offsets |

**Level 3 result (2026-12-11):** all 15 lines of the §16 block passed in a fresh Ubuntu 24.04 container in
12 minutes: uv fetched Python 3.13.18, `west update` cloned every module, the SDK 0.17.4 Linux GCC passed its
checksum, and `west build` of the freshly cloned `hacktor-workshop` (`solution`) gave **0 compiler warnings** and a
`zephyr.bin` of 1,080,904 bytes, exactly the same size as the native build on this Mac. (The log's only
"warning:" lines are `apt-get` skipping man pages.) The container is deleted afterwards; its log is kept in a
temporary folder, printed at the end of the run. The run grew the VM's disk file to 24 GB;
`podman machine ssh sudo fstrim -av` gave it back (13 GB after, see §13).

Level 3 only changes what can't run on Linux, and says so in its report: `brew install` → `apt-get install`
of the same tools; in §5 `macos-x86_64` → `linux-x86_64`, `gh release download` → `wget`, `shasum` → `sha256sum`.
Level 4 needs a build of the `solution` code in `build-hacktor` or `build-hacktor-sdk101`.

**Safety:** nothing changes on the Mac. Commands that install, delete or write are only checked at level 1.
Containers are named `hacktor-check-*` and removed afterwards. Lesson learned while writing it: `west flash -d DIR -H`
silently **rebuilds** DIR first; the checker passes `--no-rebuild`.

With the VM stopped, level 2 skips the `podman` lines (their output depends on the VM's state) instead of failing.

**What no level can run** (listed as `MANUAL`): `ls /dev/cu.usb*`, the serial console (`miniterm`) and anything else on
a real USB port. The console output goes to stdout in the emulator, not to a port.

### Conventions when writing docs (so the checker can read them)

- Commands go in ```` ```bash ```` blocks. Shell commands typed on the watch go in the §15 table's first column,
  or in the README line "On the watch console:".
- `# → text` **on the same line** = what the command prints. Level 2 checks it if the command is read-only.
  Put `"exact text"` in quotes to compare exactly; words after ` (` are an explanation and are ignored.
  Write `at the time` in it for history that's no longer true (`# → 4.4.2 at the time (…)`): it's then skipped.
- Placeholders: `/dev/cu.usbmodemXXXX`, `$PORT`, `<pin>`, `[1..123]`. Level 4 fills in real values.

### What it found on its first runs (all fixed)

| Where | Problem | Fix |
|---|---|---|
| §15 table | `kernel heap` isn't a command in this firmware: the shell printed the `kernel` help list instead | Removed; the table now says `kernel heap` needs `CONFIG_SYS_HEAP_RUNTIME_STATS=y` (and `kernel reboot` needs `CONFIG_REBOOT=y`) |
| §15 b) | `esptool chip-id` warns "ESP32-S3 has no chip ID" and prints the MAC | Comment corrected: chip type, revision, features, crystal and MAC come from esptool's connection banner |
| §16 one block | After the §5 commands you're in `~/zephyr-toolchains`, so `git clone` and `west build` ran in the wrong folder | Added `cd ~/zephyrproject` |
| §3 | `cat zephyr/VERSION  # → 4.4.2`: true when written, not since the switch to v4.4.0 (§10) | Marked `at the time` |
| §16 | `du -sh zephyr modules`: 1.4G now, not 1.5G | Updated, with the date |
| `scripts/ocw2md.py` | No `-h` (it treated `-h` as a file name) | Added `-h` / `--help` |

Confirmed working in the emulator (level 4, 2026-12-11, native `solution` build): every documented shell command
(`device list`, `i2c scan i2c@60027000` → 15, 36, 5a, 6a, plus esp-emu's own EEPROM at 50; `i2c read_byte … 0x0f`
→ `0x6a`; `gpio get`; `kernel thread list/stacks`, `kernel uptime/version`; `wifi status/scan`; `net iface`;
`hello`, `app`, `notify`, `quiz`), and `esptool chip-id`, `flash-id`, `get-security-info`, `read-flash 0 ALL`
(8 MB in 87 s), both `west flash` commands and the §17 `esptool write-flash` (all with "Hash of data verified").
The one exception is `buzz`, an **emulator limit**: the DRV2605 driver waits at boot for a bit the real chip clears by
itself, which a fake register chip can't do (`haptic: driver init failed: -116`), so `buzz` answers -19.

---

## 19. Searching the books in `backup/`: `scripts/books.py` (2026-12-11)

`backup/` (gitignored) holds four PDFs bought as personal copies. Reading a whole PDF is slow and costly for the AI
(178 to 448 pages each), so `books.py` turns each one into **one text file per page**, with the table of contents and both
page numbers, and searches that. The text lives in `backup/text/`, so it's never committed either.

| Slug | Book | PDF pages | Chapters |
|---|---|---|---|
| `zephyr-cookbook` | *Zephyr RTOS Cookbook* (Jamil, Bourjilat, Packt) | 224 | 8: intro, west and app structure, Kconfig, devicetree, driver model, startup and threads, subsystems, user mode |
| `bare-metal-c` | *Bare-Metal Embedded C Programming* (Gbati, Packt 2024) | 448 | 18: registers, toolchain, linker script and startup, Make, CMSIS, GPIO, SysTick, timers, UART, ADC, SPI, I2C, EXTI, RTC, watchdog, DMA, power |
| `arm-debugging` | *Practical Debugging for Embedded ARM Systems* (Vidović, Packt 2026) | 178 | 5: history, debug interfaces, basic features (breakpoints, printf/RTT, call stack), advanced (tracing, RTOS awareness, power), practice (crashes, watchdogs, RTOS pitfalls, memory bugs) |
| `armv8-reversing` | *Reverse Engineering Armv8-A Systems* (Kim, Packt 2025) | 447 | 15: Arm64 architecture and instructions, ELF, reverse engineering, Linux kernel, static and dynamic analysis, uftrace, TrustZone, Arm security features |

Adding a book (2026-12-11, the two Arm books): move the PDF into `backup/` with a readable name (`Title (Author, Publisher Year).pdf`),
add a line to `BOOKS` at the top of `books.py` (part of the file name → slug and short title), then run `index` again.
Books already indexed are skipped. ~16 s for both new books.

```bash
mv -n ~/Desktop/9781835088920.pdf "backup/Reverse Engineering Armv8-A Systems (Austin Kim, Packt 2025).pdf"
mv -n ~/Desktop/9781806673117.pdf "backup/Practical Debugging for Embedded ARM Systems (Nino Vidović, Packt 2026).pdf"
```

```bash
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor

# Once (and after adding a PDF to backup/): extract the text. ~20 s per two books; books already indexed are skipped.
# `uv run` reads the script's PEP 723 header and fetches pypdf (+ Pillow) into uv's own cache:
# nothing is installed in the system or in a venv.
uv run --no-project scripts/books.py index

# Search: a regex, case-insensitive, in every book. Skips contents, preface and index pages (--all keeps them).
python3 -I scripts/books.py search 'k_work_submit'
python3 -I scripts/books.py search 'linker script' --book bare-metal-c -C 2   # 2 lines of context
python3 -I scripts/books.py toc --book zephyr-cookbook                         # chapters and sections, with pages
python3 -I scripts/books.py show zephyr-cookbook 161                            # the text of PDF page 161

# The pictures one page draws (figures, screenshots), saved under backup/text/<book>/img/:
uv run --no-project scripts/books.py images zephyr-cookbook 27
```

Results look like `zephyr-cookbook p.140 (PDF 161)  How to do it…`: **printed page 140**, which is **page 161 of the
PDF file**, in the section "How to do it…". Use the printed number to talk about the book and the PDF number to open it
(a PDF viewer's "go to page", or `show`).

How the text was made (and checked):

- **pypdf's layout mode** (`extract_text(extraction_mode="layout")`) keeps the indentation of code listings and the
  page's running header. Checked on the Cookbook's devicetree macros page (PDF 114) and a workqueue listing (PDF 161).
- The publisher's index anchors (`idx_53cfa515`) are removed from the text.
- Page numbers come from the PDF's page labels (`Cover`, `i`…`xx`, then `1`…), the contents from its bookmarks.
  The debugging book's PDF has no page labels, so `index` reads the printed number from each page's running header
  and uses the most common offset (there, PDF page = printed page + 23; earlier pages are `front`). Bookmarks split as
  `1` + `A Brief History…` are joined into `Chapter 1: A Brief History…`.
- `index` skips a book whose PDF didn't change (size and date in `meta.json`); `--force` redoes it.

**Figures:** pages share one pool of pictures inside the PDF (69 in the Cookbook), so `images` keeps only the ones
the page actually draws. Checked: PDF 27 gives exactly Figure 1.1 (the build-flow diagram); PDF 114 (text and code)
gives none. A diagram drawn with lines instead of a picture can't be saved this way: for that, look at the whole page.

**Whole pages as images:** poppler's `pdftoppm` renders a PDF page as a picture. The AI's Read tool uses it to show
PDF pages (`pages: "27"`), so it sees the page as printed: layout, figures, code boxes.

```bash
brew install poppler   # 2026-12-11: poppler 26.12.0. On this Intel Mac Homebrew builds most of it from source
                       # (25 formulae; gnupg's test suite is the slow part): about 2 h 15 min (13:09 → 15:25).
pdftoppm -v            # → pdftoppm version 26.12.0
```

To check a long `brew install` is still alive, from another terminal: `ls -lt ~/Library/Logs/Homebrew/*/ | head -5`.
If the newest log's time keeps changing, it's working.

**Copyright:** these are bought books. The AI summarises and cites the page (`p.140 (PDF 161)`); it doesn't paste long
passages or whole listings into answers or into this repo. The book's own code samples are public on GitHub
(links in the README's Resources).

---

## 20. Keeping the AI's context small: what we took from the Jev paper (2026-12-12)

> Partly revised the same day by §21: the generic reading advice and the commands table described below were cut
> or moved after an audit.

*Jev Engineering for Coding Agents* ([PDF](https://jevforagents.com/media/Jev-Engineering-for-Coding-Agents.pdf),
Sep 2026, 12 pages) is an independent summary of design notes by Diogo Almeida (TypeSafe) about how coding agents
spend tokens. Its estimate for a typical session: reading files about 35%, searching about 14%, command output about
15%, writing code only 4–10%. Its fix: don't let context pile up; assemble it on purpose for each question.

Most of the paper is about building the agent itself (deciding per turn whether to reuse the model's cache, a router
that picks tools for the model, scoring every chunk of context). A skill can't change those. What a skill *can*
change is what it tells the agent to read, when, and how much. So:

| Paper's idea | What the skill does now |
|---|---|
| Reading and searching dominate the budget | SKILL.md has an "Assemble context per question" section: start from the question, read one section, search code then read a range, filter command output |
| Query-aware compression beats one summary for all (the "visibility ladder") | `scripts/section.py` prints one section of a long file. setup-log.md is 9,714 words; §15 f alone is 443 |
| Tools disclosed in tiers: a cheap map first, detail on demand | SKILL.md went from 2,475 to ~1,360 words. Its long sections became one row each in a "Load when" table naming the exact section to read |
| Conditional instructions, a footguns file per area, reloaded when the condition holds | `references/gotchas.md`, one section per situation (building, flashing, shell, emulator, option 2, crashes, books, docs). The skill says to load a section before working in that area and to reload it when switching, rather than trusting an earlier read |
| Routing to a cheaper model costs more when it reloads the whole context | Subagents only for self-contained read-only lookups, with a short purpose-written brief and a short answer back |
| Programmable permissions: allow / ask / deny | A "Commands: run, ask, never" table, e.g. `read-flash` runs, `west flash` asks, `erase-flash` before the factory backup never |
| Routing by data sensitivity | The books in `backup/` must never be sent to an outside service (also in gotchas → books) |

Not applied: the per-turn cache decision, a tool router, background agents sharing one retrieval pass, and model
routing. Those belong to the agent program (Claude Code, Codex), not to a skill.

```bash
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/section.py references/setup-log.md          # list sections: line, words, heading
python3 -I scripts/section.py references/setup-log.md 15/f     # one sub-section
python3 -I scripts/section.py references/gotchas.md flashing   # the traps for one situation
```

A query matches a heading that starts with it (then a space, `.` or `)`), else one that contains it; `A/B` looks for
B inside A. If several headings match, it lists them and exits with code 1. Headings inside code blocks are ignored.

What a typical question costs to load (words; a token is roughly 0.75 words). "Before" assumes the agent read the
whole setup log, since SKILL.md pointed to "§15" with no way to read just that part:

| Question | Before | After |
|---|---|---|
| "How do I read this crash?" | SKILL.md 2,475 + setup-log.md 9,714 = 12,189 | SKILL.md ~1,360 + §15 f 443 = ~1,800 |
| "Flashing fails" | SKILL.md 2,475 + setup-log.md 9,714 = 12,189 | SKILL.md ~1,360 + gotchas → flashing 159 + hardware.md 809 = ~2,330 |

---

## 21. Auditing the skill: what still earns its place (2026-12-12)

Addy Osmani's [Audit Your Agent Files](https://www.oreilly.com/radar/audit-your-agent-files/) (O'Reilly Radar,
2026-12-11) asks a different question from the Jev paper (§20). Jev is about what to load for one question; Osmani is
about whether an instruction should exist at all, since agent files go stale as models and agent programs improve.
His evidence: context files didn't make agents more correct across 288 runs, but did make them work more efficiently
(for example, running targeted tests after being told the full suite is slow). So keep only what the model can't
infer (the right checks, expensive commands, what must stay untouched, unusual conventions) and turn rules that must
always hold into a test, hook or permission instead of prose.

What the audit found and changed:

| Finding | Change |
|---|---|
| §20 added generic advice that Claude Code and Codex already follow (search then read a range, when to use subagents, filter output) | SKILL.md's "Assemble context per question" became "Reading the references": only `section.py` and the gotchas rule, which are specific to this repo. The build-output filter stays in gotchas → building |
| The same fact in several files: `west sdk install` 3 times, I2C addresses in 3 files, `env.sh`, `uv pip`, `-H` rebuild, Podman start in 2 | One home per fact. Environment stays in SKILL.md; gotchas.md keeps only traps SKILL.md doesn't state; the "Load when" table's key-fact cells that repeated gotchas are empty |
| The run / ask / never table was prose that nothing enforced | `.claude/settings.json` at the repo root: **deny** `esptool … erase-flash` and `west sdk install`; **ask** before `west flash`, `esptool … write-flash` and `git push`. SKILL.md keeps one short paragraph for agents that don't read that file (Codex) |
| Repo rules (doc checker must pass, commit only when asked) lived in the mentor skill, which loads for Zephyr questions, not when editing the repo | `AGENTS.md` at the repo root (Codex reads it), and `CLAUDE.md` containing `@AGENTS.md` (Claude Code imports it) |

Sizes: SKILL.md 2,475 words (before §20) → 1,361 (§20) → 1,130; gotchas.md 1,018 → 907.

The permission rules use Claude Code's `*` wildcard. If you really need to erase the flash (after the factory backup
in §15 b exists), run the command yourself in a terminal.

Left for later:
- **Facts dated by the workshop.** "Preparing for Saturday", "`local.conf` doesn't exist until Saturday", "Stay on
  v4.4.0 until after the workshop", §9 "not yet tested". Update them once the real watch has been flashed.
- **A removal test** (the article's suggestion): ask a few typical questions (a crash, flashing fails, TODO 7.1) with
  and without the skill and compare the answers.
- **Your own setup**, outside this repo: run `/doctor` inside a `claude` session (not `claude doctor` in the shell,
  which only checks the install). It reviews unused skills, MCP servers and an over-long CLAUDE.md.

---

## 22. Saving logs to files: `scripts/logrun.py` (2026-12-12)

The serial console, `west build`, `west flash` and the emulator only print to the terminal: once it scrolls or closes,
the output is gone, and miniterm has no option to write a file. `scripts/logrun.py` runs any command and also saves
what it prints to `~/zephyrproject/logs/`, with a name that says when, at which workshop step, and what:

```text
2026-12-12_143210_step-07-dirty_console.log     date_time_STEP_LABEL.log
latest_console.log -> (the newest console log)  one per label
```

Two runs with the same label in the same second get `…_console.log` and `…_console-2.log`: a log is never
overwritten, and `latest_LABEL.log` is replaced in one step, so it never points nowhere.

STEP is the git tag checked out in `~/zephyrproject/hacktor-workshop` (`step-07`, `solution`), plus `-dirty` when you
have uncommitted changes; the full `git describe` (with the commit) is in the file's header, with the command, the
folder, the start time and, at the end, the exit code.

In a terminal it runs the command under macOS's `script`, which records a terminal session, so the console stays
interactive (typing shell commands on the watch works, `Ctrl+]` still exits). Without a terminal, like an AI agent's
shell, it copies the output line by line instead. When the command ends it removes colour codes and carriage returns
from the file (`--raw` keeps them). Its exit code is the command's. If whatever reads its output stops early
(`… | head`), it keeps saving the rest to the log.

From `~/zephyrproject`, after `source env.sh`:

```bash
cd ~/zephyrproject
L=~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor/scripts/logrun.py
python3 -I $L console -- python -m serial.tools.miniterm --dtr 0 --rts 0 /dev/cu.usbmodemXXXX 115200
python3 -I $L build -- west build -b esp32s3_devkitc/esp32s3/procpu -d build-hacktor hacktor-workshop
python3 -I $L flash -- west flash -d build-hacktor --esp-device /dev/cu.usbmodemXXXX
```

The emulator has it built in: `emu.py --log` saves as label `emu`, `--log NAME` as label NAME:

```bash
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/emu.py --log --fake-imu 42 --seconds 75 -- --inject-on 'radio stays off' --inject 'app\r'
```

Tested: that emulator run saved a 77-line log ending in `steps:   42` and `exit code 255` (255 = `--seconds` stopped it,
§12), with no colour codes left. Reading a saved log, don't open the whole file; start from the first problem:

```bash
grep -n -m1 -B5 -A20 -E "FATAL EXCEPTION|error|failed" ~/zephyrproject/logs/latest_console.log
```

Other options: `--dir` for another folder, `--repo` for another checkout to take the step from. The logs folder is
outside this repo, so nothing gets committed by accident.

---

## 23. One folder per step, published as your own repo: `scripts/step.py` (2026-12-12)

The guide does every step on one branch, `mywatch`, in `hacktor-workshop` itself (§10). Instead, each step gets its own
folder you can keep, compare, rebuild and publish, with that step's logs inside:

```text
~/zephyrproject/hacktor-workshop/        the organisers' checkout: stays on main, untouched
├── local.conf                           your settings (Wi-Fi, watch id), once for all steps
└── steps/                               YOUR git repository (hidden from the checkout's git status)
    ├── README.md, LICENSE, .gitignore   written by `step.py init`; LICENSE = GPL v3, as the workshop code
    ├── step-01/                         a complete app: src/, prj.conf, app.overlay, …
    │   ├── local.conf -> ../../local.conf   a link, never committed
    │   ├── logs/                        console, build and flash logs of this step (§22); NOT committed
    │   ├── logs-shared/                 redacted copies to publish: `step.py share-logs N`
    │   ├── screenshots/                 PNGs of this step (`tools/screenshot.py`)
    │   └── NOTES.md                     your own notes on this step, if you write any
    ├── step-02/
    └── …
~/zephyrproject/build-step-01/, build-step-02/, …   one build folder per step (~190 MB each, not in git)
```

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/step.py init                  # once (done 2026-12-12)
python3 -I scripts/step.py start 1               # steps/step-01 from the official tag step-01; lists TODO 1.x
python3 -I scripts/step.py build 1 -p            # -p the first time in a step
python3 -I scripts/step.py flash 1 /dev/cu.usbmodemXXXX
python3 -I scripts/step.py console 1 /dev/cu.usbmodemXXXX   # exit: Ctrl+]
python3 -I scripts/step.py status                # which steps exist, built / out of date, committed, last log
python3 -I scripts/step.py share-logs 1          # redacted copies of step-01's logs, to publish
```

**Starting the next step.** `step.py start 2` copies your `step-01` (without its logs, screenshots and `NOTES.md`:
they describe that step only) and brings in only what the organisers changed between tags `step-01` and `step-02`,
file by file:

- a file you didn't touch: the official new version;
- a file you changed, on other lines than they did: both changes, merged (`git merge-file`);
- the same lines changed by both (typically your solution of a TODO vs their official one): their version wins
  there, as with the guide's `git merge -X theirs`. It lists those files, so you can compare with your previous step.
  If your other edits in such a file were kept (a bonus that added new code), the result is part yours, part theirs
  and may not build: it gets a WARNING with the commands to compare it with the official file or take that whole
  (§24, Step 5, point 1). If nothing of yours is left in it, it gets a NOTE with the `diff` against your previous
  step: harmless for TODO solutions, but a helper you added there that other files use is gone (§24, Step 8,
  point 1);
- your own new files come along;
- `local.conf` is checked against the new step's `local.conf.example`: a setting the step doesn't know yet (it would
  stop the build) gets a WARNING, and new ones to copy in (step 10: watch id, Wi-Fi, broker) get a note;
- a file you removed or renamed that the organisers changed: reported as a **CONFLICT**, not recreated. It prints
  the `git diff` of their changes, so you can apply them to your renamed file by hand.

Fell behind or stuck: `step.py start 5 --fresh` takes the official step-05 with none of your code. A folder that
already exists is never overwritten: `--replace` moves the old one to `steps/.trash/` first. Whenever a step folder is
created, its old `build-step-NN` is deleted, so the firmware of a replaced folder can't be flashed by mistake.
`status`, `flash` and `emu` call a build "out of date" when a source file is newer than the firmware or the build came
from another folder; `flash` and `emu` refuse it until you build again.

**Commit as you go** (in `steps/`, your repository):

```bash
cd ~/zephyrproject/hacktor-workshop/steps
git add -A && git commit -m "step 1 done"
```

The log names say `step-01-dirty` while the folder has uncommitted changes.

**Logs and privacy.** The raw logs in `step-NN/logs/` are in `.gitignore`, so `git add -A` never stages them: the
console prints your watch id, name, Wi-Fi network, the broker's and the watch's IP address and MAC (`~` replaces only
your home folder, §22). To publish a step's logs, `step.py share-logs N` writes copies to `step-NN/logs-shared/` with
the values from your `local.conf` (owner, watch id, Wi-Fi name and password, broker), MAC addresses, IPv4 addresses
and MAC-made ids (`w1a2b3c`) replaced by `<owner>`, `<watch_id>`, `<ip>`, …, and your home folder by `~` (the log of a
run that was stopped keeps it otherwise). Read them before committing: anything
else you typed at the console stays as is. `local.conf`, build folders and `.trash/` are in `.gitignore` too.

**Publishing** (a public repo; your choice of name). Done on 2026-12-12 after step 2: **https://github.com/costinEEST/hacktor-watch-steps**

```bash
cd ~/zephyrproject/hacktor-workshop/steps
gh repo create hacktor-watch-steps --public --description "My Hacktor Watch Zephyr workshop (ROSEdu, 2026-12-12), one folder per step, with logs and screenshots" --source . --remote origin --push
```

GitHub then showed it public, detected the licence as GPL-3.0, and had all five commits. From then on, each step's
commit is followed by `git push` (the repo's `main` tracks `origin/main`).

The workshop code is GPL v3, so your repo must stay GPL v3: keep `LICENSE`, and the README `init` writes credits
hacktorwatch/hacktor-workshop and says the changes are yours.

Codex's review (same day) found three problems, fixed and retested on a copy: raw logs were staged by `git add -A`
(now ignored, `share-logs` added); a replaced step still counted as built (old build now deleted, "out of date"
check added); a renamed file came back with the official content (now a CONFLICT).

Tested on a copy of the workshop repo: init; start 1; an edit to TODO 1.1's lines and to an unrelated line; start 2
(the unrelated edit kept, the official step-1 solution won on the TODO lines, own new file kept, no conflict markers);
`build 2 -p` (exit 0, `dram0` 37.9%, log in `step-02/logs/` named `…_step-02-dirty_build.log`); `--fresh`,
`--replace`, errors for a missing build or step. Not tried yet: `flash`, `console` and `emu` through step.py, on a
real watch.

---

## 24. Workshop day, step by step (2026-12-12)

What was actually run on the real watch, in order, with the outputs. The commands run from the skill folder after
`source ~/zephyrproject/env.sh`; the step code is in `~/zephyrproject/hacktor-workshop/steps/step-NN` (§23). Raw logs
are in each step's `logs/` (not committed); redacted copies in `logs-shared/` are committed in the steps repo.

### Step 1: Hello

**Before starting:** the watch answered on `/dev/cu.usbmodem14201` and its factory firmware was backed up and verified
(§15 g). `local.conf` didn't exist yet: fine for step 1 (no Wi-Fi), but the owner name stays the Kconfig default
`hacker` until `hacktor-workshop/local.conf` sets `CONFIG_HACKTOR_OWNER`.

**1. Create the step folder.**

```bash
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/step.py start 1
```

```text
created ~/zephyrproject/hacktor-workshop/steps/step-01 from the official step-01
note: ~/zephyrproject/hacktor-workshop/local.conf doesn't exist yet: the firmware builds offline (radio off)
TODOs of step 1:
src/main.c:25: * TODO 1.1: add a shell command called "hello" that answers with
```

At this tag `src/main.c` has a `main()` that prints one line and returns (the shell keeps running in its own thread),
and the TODO 1.1 comment below it.

**2. Build it unchanged** (first build of a step: `-p`):

```bash
python3 -I scripts/step.py build 1 -p
```

Exit code 0, no warnings, about one minute. The memory summary at the end of the log:

```text
           FLASH:      143472 B    8388352 B      1.71%
     dram0_0_seg:       61304 B     399108 B     15.36%
```

**3. Keep the starting point** in the steps repo, so later diffs show only my own work. `share-logs` first, so the
build log goes in as a redacted copy (it had nothing to redact: no `local.conf` values, MACs or IPs):

```bash
python3 -I scripts/step.py share-logs 1
cd ~/zephyrproject/hacktor-workshop/steps && git add -A && git commit -m "Step 1: official start (tag step-01), first build"
```

**4. Flash it** (this replaced the factory firmware; it's in `backup/`, §15 g):

```bash
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/step.py flash 1 /dev/cu.usbmodem14201
```

```text
-- runners.esp32: Flashing esp32 chip on /dev/cu.usbmodem14201 (921600bps)
Connected to ESP32-S3 on /dev/cu.usbmodem14201:
Flash will be erased from 0x00000000 to 0x00023fff...
Wrote 143472 bytes at 0x00000000 in 0.9 seconds (1295.8 kbit/s).
Verifying written data...
Hash of data verified.
Hard resetting via RTS pin...
```

Only the first 144 KB were erased and written; the rest of the 8 MB still holds old factory data, which this firmware
never reads.

**5. Check the console.** miniterm needs a terminal, so for the record `scripts/shell_send.py` (added for this; it
opens the port with DTR and RTS off, types each command and prints the replies) ran through `logrun.py`, saving into
`step-01/logs/` (`""` = press Enter):

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/logrun.py --dir ~/zephyrproject/hacktor-workshop/steps/step-01/logs --step step-01 console -- python scripts/shell_send.py /dev/cu.usbmodem14201 "" "kernel uptime" "kernel thread list" "device list" "hello"
```

By hand, the same is `python3 -I scripts/step.py console 1 /dev/cu.usbmodem14201`, then type the commands. The
output, colour codes removed (log `step-01/logs-shared/2026-12-12_113027_step-01_console.log`):

```text
ESP-ROM:esp32s3-20210327
rst:0x15 (USB_UART_CHIP_RESET),boot:0x8 (SPI_FAST_FLASH_BOOT)
SHA-256 comparison failed:
Calculated: 352540352837ad0917cba6f03d2f41c19e48061ebb2c70c714051b016a32468b
Expected: 0000000090310000000000000000000000000000000000000000000000000000
Attempting to boot anyway...
I (soc_init): ESP Simple boot
I (soc_init): chip revision: v0.2
I (flash_init): SPI Flash Size : 8MB
I (spi_flash): detected chip: gd
*** Booting Zephyr OS build v4.4.0 ***

Hacktor Watch, step 1. Owner: hacker
hacktor:~$ kernel uptime
Uptime: 3254 ms
hacktor:~$ kernel thread list
*0x3fc96760 shell_uart   priority 14   stack 4096, usage 1664 (40 %)
 0x3fc96680 logging      priority 14   stack 1024, usage  304 (29 %)
 0x3fc968d0 idle         priority 15   stack 1024, usage  208 (20 %)
hacktor:~$ device list
- clock (READY)
- gpio@60004800 (READY)   DT node labels: gpio1
- gpio@60004000 (READY)   DT node labels: gpio0
- uart@60038000 (READY)   DT node labels: usb_serial
- uart@60000000 (READY)   DT node labels: uart0
hacktor:~$ hello
hello: command not found
```

(Thread and device lines shortened; the full text is in the log.) What it shows:

- **The toolchain works end to end**: the build from the Intel-Mac GCC 12 boots on the real watch.
- `rst:0x15 (USB_UART_CHIP_RESET)` and `Uptime: 3254 ms`, 12 s after flashing: opening the port restarted the watch,
  even with DTR and RTS off in pyserial. Handy here (the boot messages were captured), but expect a reset when
  connecting.
- `SHA-256 comparison failed … Attempting to boot anyway` is harmless: the ROM looks for a checksum that Zephyr's
  "simple boot" image doesn't append (the build says "SHA256 digest is not appended").
- Three threads: the shell (`*` = the one running the command), logging and idle. `main()` already returned, so it
  has no thread any more; the shell keeps going.
- Only five devices at this step: the console is `uart@60038000` = `usb_serial`, the chip's own USB. The display,
  touch and sensors come with later steps.
- `hello: command not found`: TODO 1.1 isn't done yet, as expected.

The flash and console logs went into the steps repo as redacted copies (`share-logs` replaced the MAC in the flash
log), commit "Step 1: flashed the unchanged firmware, console check".

**6. TODO 1.1: the `hello` command.** In `steps/step-01/src/main.c` the TODO comment became:

```c
/* TODO 1.1 (done): a shell command "hello" that greets with the owner's name. */
static int cmd_hello(const struct shell *sh, size_t argc, char **argv)
{
	ARG_UNUSED(argc);
	ARG_UNUSED(argv);

	shell_print(sh, "Hello from %s's watch!", CONFIG_HACKTOR_OWNER);
	return 0;
}
SHELL_CMD_REGISTER(hello, NULL, "Say hello", cmd_hello);
```

- `cmd_hello` gets the shell it was typed in (`sh`) and the words typed, like `main(argc, argv)`. `ARG_UNUSED`
  tells the compiler the arguments are ignored on purpose (no warning).
- `shell_print` is `printf` into that shell; `CONFIG_HACKTOR_OWNER` is a C string made from `Kconfig` + `local.conf`.
- `SHELL_CMD_REGISTER` puts the command into a table at build time: nothing to call at startup. It has to come after
  the function, since C needs a name declared before it's used. This is the same shape as the official solution in
  tag `step-02`, so `start 2` will find nothing to fight over.

```bash
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/step.py build 1                           # no -p: only main.c recompiles
python3 -I scripts/step.py flash 1 /dev/cu.usbmodem14201
```

Build: exit 0, no warnings, FLASH 143,532 B (60 bytes more than before). Flash: "Wrote 143532 bytes … Hash of data
verified". Then on the console:

```bash
python3 -I scripts/logrun.py --dir ~/zephyrproject/hacktor-workshop/steps/step-01/logs --step step-01-dirty console -- python scripts/shell_send.py /dev/cu.usbmodem14201 "" "hello" "help"
```

```text
Hacktor Watch, step 1. Owner: hacker
hacktor:~$ hello
Hello from hacker's watch!
hacktor:~$ help
Available commands:
  clear    : Clear screen.
  date     : Date commands
  device   : Device commands
  devmem   : Read/write physical memory
  hello    : Say hello
  help     : Prints the help message.
  history  : Command history.
  kernel   : Kernel commands
  rem      : Ignore lines beginning with 'rem '
  resize   : Console gets terminal screen size or assumes default in case the
  retval   : Print return value of most recent command
  shell    : Useful, not Unix-like shell commands.
```

**Done** (the guide's check: `hello` answers with the owner's name). The name is `hacker` until `local.conf` sets
`CONFIG_HACKTOR_OWNER`. Bonus not done yet: `hello Dan` with `SHELL_CMD_ARG_REGISTER`.

**7. Keep it.** Redacted copies of the new logs, then a commit in the steps repo:

```bash
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/step.py share-logs 1
cd ~/zephyrproject/hacktor-workshop/steps && git add -A && git commit -m "Step 1 done: hello command (TODO 1.1)"
```

The steps repo's history so far: "Step 1: official start (tag step-01), first build" → "Step 1: flashed the unchanged
firmware, console check" → "Step 1 done: hello command (TODO 1.1)". It was published after step 2 (§23, Publishing).

**8. My own name: `local.conf`.** Not needed to start step 2 (neither is the bonus, which the guide only suggests "if
you are ahead"), but step 2 writes the owner's name on the screen (TODO 2.3), so it was set now.

The first try failed. I copied `local.conf.example` from the organisers' checkout, which is on `main` (the full
solution), so it also set the step 10 settings (watch id, Wi-Fi, broker). Step 1's `Kconfig` only declares
`HACKTOR_OWNER` and `HACKTOR_STEP`, and Zephyr stops on a setting it doesn't know:

```text
~/zephyrproject/hacktor-workshop/steps/step-01/local.conf:9: warning: attempt to assign the value '"w01"' to the undefined symbol HACKTOR_WATCH_ID
~/zephyrproject/hacktor-workshop/steps/step-01/local.conf:12: warning: attempt to assign the value '"UPB-Guest"' to the undefined symbol HACKTOR_WIFI_SSID
error: Aborting due to Kconfig warnings
```

The guide is right: at step 1 you copy **that step's** example, which has only the name; step 10 adds the other
lines ("Copy the new lines from local.conf.example"). Which step declares what, from each tag's `Kconfig`:
steps 1–9 `HACKTOR_OWNER`, `HACKTOR_STEP` (+ `HACKTOR_SCREENSHOT` from step 2); step 10 adds `HACKTOR_WATCH_ID`,
`HACKTOR_WIFI_SSID`, `HACKTOR_WIFI_PSK`, `HACKTOR_MQTT_BROKER`, `HACKTOR_MQTT_PORT`. The fix:

```bash
cd ~/zephyrproject/hacktor-workshop
sed 's/^CONFIG_HACKTOR_OWNER="Ada"/CONFIG_HACKTOR_OWNER="Costi"/' steps/step-01/local.conf.example > local.conf
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/step.py build 1 -p                        # -p: first build after creating local.conf
python3 -I scripts/step.py flash 1 /dev/cu.usbmodem14201
python3 -I scripts/logrun.py --dir ~/zephyrproject/hacktor-workshop/steps/step-01/logs --step step-01 console -- python scripts/shell_send.py /dev/cu.usbmodem14201 "" hello
```

```text
Hacktor Watch, step 1. Owner: Costi
hacktor:~$ hello
Hello from Costi's watch!
```

`local.conf` lives in `~/zephyrproject/hacktor-workshop/` (one for all steps, linked from each step folder) and is in
no git repository. From now on `share-logs` replaces "Costi" in the logs with `<owner>`. So this can't happen again,
`step.py start` now compares `local.conf` with the new step's example and warns before the build would fail.

**9. Keep it:** `share-logs 1` and a commit in the steps repo, "Step 1: owner name from local.conf (Costi)". The failed
build's log keeps the example values from `main` (`w01`, `UPB-Guest`): they're the example's, not mine.

### Step 2: Light up the display

**1. Start the step** from my step 1:

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/step.py start 2
```

```text
created ~/zephyrproject/hacktor-workshop/steps/step-02 from your step-01
official changes step-01 -> step-02: 7 files taken as they are, 0 merged with yours
  you and the organisers changed the same lines; their version won there: src/main.c
TODOs of step 2:
src/display.c:46:	 * TODO 2.1: switch the display power on.
src/display.c:143:	/* TODO 2.2: the frame is ready. Switch the backlight on: gpio_pin_set_dt(). */
src/main.c:24:	 * TODO 2.3: greet yourself on the screen.
```

"Their version won" in `main.c` is my TODO 1.1 against their solution of it: they're identical, so `hello` is still
there. No `local.conf` warning: step 2's example also has only the owner name.

**2. TODO 2.1** (`src/display.c`, `display_init()`): the display has no power at boot. GPIO 18 switches the 3V3_2 rail
(display, touch, haptics); the panel's driver is skipped at boot (`zephyr,deferred-init` in `app.overlay`) and started
by `device_init(lcd)` right after this:

```c
	/* TODO 2.1 (done): backlight off until a frame is drawn, then the 3V3_2 rail on. */
	ret = gpio_pin_configure_dt(&backlight, GPIO_OUTPUT_INACTIVE);
	if (ret < 0) {
		return ret;
	}
	ret = gpio_pin_configure_dt(&periph_power, GPIO_OUTPUT_ACTIVE);
	if (ret < 0) {
		return ret;
	}
	k_msleep(POWER_SETTLE_MS);
```

`backlight` and `periph_power` are `gpio_dt_spec`s from the devicetree (controller + pin + active-high/low), so the
code never names a pin number. `GPIO_OUTPUT_ACTIVE` means "on" whatever the wiring's polarity. `k_msleep(250)` lets
the rail settle before the panel driver talks to it.

**3. TODO 2.2** (`src/display.c`, `display_wake()`): LVGL has drawn a frame into the panel's memory; light it:

```c
	/* TODO 2.2 (done): the frame is ready, make it visible. */
	ret = gpio_pin_set_dt(&backlight, 1);
	if (ret < 0) {
		return ret;
	}
```

**4. TODO 2.3** (`src/main.c`, `create_hello_screen()`): every LVGL object has a parent; the root is the screen.

```c
	/* TODO 2.3 (done): a white label with my name, in the middle of the screen. */
	lv_obj_t *label = lv_label_create(screen);

	lv_label_set_text_fmt(label, "Hello, %s!", CONFIG_HACKTOR_OWNER);
	lv_obj_set_style_text_color(label, lv_color_white(), 0);
	lv_obj_center(label);
```

Like the DOM: `lv_label_create(screen)` ≈ `screen.appendChild(document.createElement(...))`, then style and position
through functions that take the object first. The `0` in the style call is the selector (default state and part).

**5. Build**, with the `shot` shell command added for screenshots (`CONFIG_HACKTOR_SCREENSHOT=y` from the command
line, so no file of the step changes; it only adds a shell command):

```bash
python3 -I scripts/step.py build 2 -p -- -DCONFIG_HACKTOR_SCREENSHOT=y
```

Exit 0, no warnings. LVGL and the display driver make it three times bigger than step 1:

```text
           FLASH:      431520 B    8388352 B      5.14%
     dram0_0_seg:      152496 B     399108 B     38.21%
```

**6. Flash**: "Wrote 431520 bytes at 0x00000000 in 2.5 seconds … Hash of data verified".

```bash
python3 -I scripts/step.py flash 2 /dev/cu.usbmodem14201
```

**7. Check it.** A screenshot over USB with the organisers' `tools/screenshot.py` (it types `shot`, decodes the rows
of pixels the watch prints and writes a PNG), then the console:

```bash
D=~/zephyrproject/hacktor-workshop/steps/step-02
mkdir -p $D/screenshots
python3 -I scripts/logrun.py --dir $D/logs --step step-02-dirty console -- python $D/tools/screenshot.py /dev/cu.usbmodem14201 app hello @shot $D/screenshots/step02_hello.png
python3 -I scripts/logrun.py --dir $D/logs --step step-02-dirty console -- python scripts/shell_send.py --boot 3 /dev/cu.usbmodem14201 "" app hello "device list"
```

The screenshot (480×480, `steps/step-02/screenshots/step02_hello.png` in the steps repo): a black round screen with
"Hello, Costi!" in white in the middle. The console:

```text
Hacktor Watch, step 2. Owner: Costi
hacktor:~$ app
owner:   Costi (step 2)
display: on
hacktor:~$ hello
Hello from Costi's watch!
hacktor:~$ device list
- clock (READY)
- gpio@60004800 (READY)   DT node labels: gpio1
- gpio@60004000 (READY)   DT node labels: gpio0
- uart@60038000 (READY)   DT node labels: usb_serial
- uart@60000000 (READY)   DT node labels: uart0
- spi@60024000 (READY)    DT node labels: spi2
- mipi_dbi (READY)
- gc9a01@0 (READY)        DT node labels: lcd
```

New since step 1: the SPI bus (`spi2`), the MIPI-DBI layer the display driver talks through, and the GC9A01 panel
itself (`lcd`), all READY; no `display: panel init failed`. **Done** (the guide: "your name is on the watch"). Bonus
not done (colour, big font, a second label).

**8. Keep it:**

```bash
python3 -I scripts/step.py share-logs 2
cd ~/zephyrproject/hacktor-workshop/steps && git add -A && git commit -m "Step 2 done: display on, hello on screen (TODO 2.1-2.3)"
```

**9. Publish the steps repo.** Before going public, a check of what it held: 55 files, 436 KB, five commits; logs only
as redacted copies; the screenshot shows "Hello, Costi!" (images aren't redacted); `local.conf` and raw logs in no
commit. Then (`gh` logged in as the repo owner):

```bash
cd ~/zephyrproject/hacktor-workshop/steps
gh repo create hacktor-watch-steps --public --description "My Hacktor Watch Zephyr workshop (ROSEdu, 2026-12-12), one folder per step, with logs and screenshots" --source . --remote origin --push
gh repo view costinEEST/hacktor-watch-steps --json visibility,url
gh api repos/costinEEST/hacktor-watch-steps/license --jq .license.spdx_id   # → GPL-3.0
```

Result: https://github.com/costinEEST/hacktor-watch-steps, public, GPL-3.0, steps 1 and 2. Next steps end with
`git add -A && git commit -m "..." && git push` in `~/zephyrproject/hacktor-workshop/steps`.


**10. Bonus: colour, big font, position, a second label** (`src/main.c`, `create_hello_screen()`). `prj.conf` already
had `CONFIG_LV_FONT_MONTSERRAT_32=y`, so only `main.c` changed:

```c
	/* TODO 2.3 (done): a label with my name, a little above the middle of the screen. */
	lv_obj_t *label = lv_label_create(screen);

	lv_label_set_text_fmt(label, "Hello, %s!", CONFIG_HACKTOR_OWNER);
	/* Bonus: orange, in the 32 px font (CONFIG_LV_FONT_MONTSERRAT_32 in prj.conf). */
	lv_obj_set_style_text_color(label, lv_palette_main(LV_PALETTE_ORANGE), 0);
	lv_obj_set_style_text_font(label, &lv_font_montserrat_32, 0);
	/* Centred, then moved 20 px up to make room for the second label. */
	lv_obj_align(label, LV_ALIGN_CENTER, 0, -20);

	/* Bonus: a second label of my own, light blue, 24 px below the middle. */
	lv_obj_t *subtitle = lv_label_create(screen);

	lv_label_set_text(subtitle, "Zephyr + LVGL");
	lv_obj_set_style_text_color(subtitle, lv_color_hex(0x5AC8FA), 0);
	lv_obj_set_style_text_font(subtitle, &lv_font_montserrat_20, 0);
	lv_obj_align(subtitle, LV_ALIGN_CENTER, 0, 24);
```

In DOM terms:

- `lv_palette_main(LV_PALETTE_ORANGE)` is a named colour from LVGL's Material palette, like `color: orange` in CSS.
  `lv_color_hex(0x5AC8FA)` is `color: #5AC8FA`: the same six hex digits, written as a C number.
- `lv_obj_set_style_text_font(label, &lv_font_montserrat_32, 0)` is `label.style.font = "32px Montserrat"`, with one
  difference: there are no web fonts to load. Each size is a table of glyph bitmaps compiled into the firmware, and
  only the sizes switched on in `prj.conf` exist. The `&` passes the table's address, like passing an object by
  reference in JS. Using a size that isn't switched on fails at link time ("undefined reference"), not at run time.
- `lv_obj_align(label, LV_ALIGN_CENTER, 0, -20)` is like `position: absolute; left: 50%; top: 50%;
  transform: translate(-50%, -50%) translateY(-20px)`: pick an anchor of the parent (here its centre), then shift by
  x, y pixels. y grows downwards, as in CSS. `lv_obj_center(label)` from TODO 2.3 is the same call with 0, 0.
- The second label is a second `appendChild` on the same parent; each object gets its own styles (no cascade from
  the first label).

The screen is 240×240 and round (the screenshot doubles it to 480×480), so the 32 px line must stay near the middle:
"Hello, Costi!" is about 190 px wide, and 20 px above the centre the circle is still about 236 px wide.

Build (no `-p`: `prj.conf` didn't change), flash, screenshot:

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/step.py build 2 -- -DCONFIG_HACKTOR_SCREENSHOT=y
python3 -I scripts/step.py flash 2 /dev/cu.usbmodem14201
D=~/zephyrproject/hacktor-workshop/steps/step-02
python3 -I scripts/logrun.py --dir $D/logs --step step-02-dirty console -- python $D/tools/screenshot.py /dev/cu.usbmodem14201 @shot $D/screenshots/step02_bonus.png
```

Build exit 0, no warnings; the firmware grew by 67728 bytes:

```text
           FLASH:      499248 B    8388352 B      5.95%
     dram0_0_seg:      152496 B     399108 B     38.21%
```

That growth is the 32 px font. It was switched on in `prj.conf` since step 2 started, but nothing used it, so the
linker dropped it; now `main.c` takes its address and its glyphs are kept. RAM (`dram0_0_seg`) didn't change: fonts
stay in flash. Flash: "Wrote 499248 bytes at 0x00000000 in 2.9 seconds … Hash of data verified". Screenshot:
"saved …/step02_bonus.png (480x480)".

The screenshot (`steps/step-02/screenshots/step02_bonus.png` in the steps repo): "Hello, Costi!" in orange, in the
big font, a little above the middle, and "Zephyr + LVGL" in light blue below it. **Bonus done.**

**11. Readability check, and a bigger subtitle.** Is it readable for people with weak eyesight? WCAG contrast ratios
of the colours on black (relative luminance, as WCAG 2 defines it):

| Text | Contrast | WCAG |
|---|---|---|
| orange `#FF9800` | 9.7 : 1 | AAA (needs 7 : 1) |
| light blue `#5AC8FA` | 11.1 : 1 | AAA |
| white (step 2 before the bonus) | 21 : 1 | maximum |

Contrast is fine, and orange/blue stays distinguishable for red-green colour blindness (colour carries no meaning here
anyway). Size is the weak point: on a 1.28-inch 240×240 panel (my assumption; the repo doesn't give the size) a pixel
is about 0.135 mm, so the 32 px line is about 4.3 mm, but the 20 px subtitle is only about 2.7 mm, with strokes about
2 px thick (LVGL's built-in Montserrat has no bold). That's hard at a glance with low vision. The CSS habit holds:
make text bigger before changing its colour. `CONFIG_LV_FONT_MONTSERRAT_24=y` was already in `prj.conf`, so the
subtitle went to 24 px, 2 px lower to keep the gap:

```c
	/* Bonus: a second label of my own, light blue, 24 px, 26 px below the middle. */
	lv_obj_t *subtitle = lv_label_create(screen);

	lv_label_set_text(subtitle, "Zephyr + LVGL");
	lv_obj_set_style_text_color(subtitle, lv_color_hex(0x5AC8FA), 0);
	lv_obj_set_style_text_font(subtitle, &lv_font_montserrat_24, 0);
	lv_obj_align(subtitle, LV_ALIGN_CENTER, 0, 26);
```

Same commands as point 10 (the screenshot overwrites `step02_bonus.png`):

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/step.py build 2 -- -DCONFIG_HACKTOR_SCREENSHOT=y
python3 -I scripts/step.py flash 2 /dev/cu.usbmodem14201
D=~/zephyrproject/hacktor-workshop/steps/step-02
python3 -I scripts/logrun.py --dir $D/logs --step step-02-dirty console -- python $D/tools/screenshot.py /dev/cu.usbmodem14201 @shot $D/screenshots/step02_bonus.png
```

Build exit 0, no warnings. 6900 bytes more: the 24 px font replaces the 20 px one, which nothing uses now:

```text
           FLASH:      506148 B    8388352 B      6.03%
     dram0_0_seg:      152496 B     399108 B     38.21%
```

Flash: "Wrote 506148 bytes at 0x00000000 in 2.9 seconds … Hash of data verified". The screenshot: same layout, the
subtitle clearly larger and still well inside the circle.

### Step 3: Touch

**1. Start the step** from my step 2:

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/step.py start 3
```

```text
created ~/zephyrproject/hacktor-workshop/steps/step-03 from your step-02
official changes step-02 -> step-03: 3 files taken as they are, 0 merged with yours
  you and the organisers changed the same lines; their version won there: src/display.c, src/main.c
TODOs of step 3:
src/main.c:25:	 * TODO 3.1: make the dot follow the finger.
src/main.c:61:	 * TODO 3.2: ask LVGL to call touch_cb when `screen` is touched:
Build: step.py build 3 -p   (first build of a step: -p)
```

"Their version won" costs nothing in `display.c` (TODOs 2.1 and 2.2 are the same code as mine, only the comments
differ), but in `main.c` it replaced my step 2 bonus: the greeting is the organisers' again, white "Hello,\nCosti!"
in 20 px on two lines, without my second label. The bonus stays in `step-02/`. The orange dot of this step is the same
orange as my bonus greeting, so their white text is the clearer background for it anyway.

What step 3 adds (diff against my step 2):

- `app.overlay`: the I2C1 bus (SDA GPIO 8, SCL GPIO 9, pull-ups) and the CST816 touch controller at address 0x15,
  with `zephyr,deferred-init` (it sits on the 3V3_2 rail, off at boot), and `zephyr,touch = &touch_panel` in
  `chosen`, which tells LVGL which input device is the pointer.
- `prj.conf`: `CONFIG_I2C`, `CONFIG_I2C_SHELL`, `CONFIG_INPUT`, and an input thread at priority 2, above the UI
  thread (5), so touches don't queue behind a redraw.
- `src/display.c`: `device_init(touch)` right after the panel, once the rail is up.
- `src/main.c`: a hidden 24 px orange dot and an empty `touch_cb()`.

`local.conf` came over with only the owner name: no warning.

**2. TODO 3.1** (`src/main.c`, `touch_cb()`): LVGL calls it with an event; the code says which one.

```c
static void touch_cb(lv_event_t *event)
{
	/* TODO 3.1 (done): the dot follows the finger and hides when it leaves. */
	if (lv_event_get_code(event) == LV_EVENT_RELEASED) {
		lv_obj_add_flag(dot, LV_OBJ_FLAG_HIDDEN);
		return;
	}

	lv_point_t point;

	lv_indev_get_point(lv_indev_active(), &point);
	/* lv_obj_set_pos() places the top-left corner: shift by half the dot. */
	lv_obj_set_pos(dot, point.x - DOT_SIZE / 2, point.y - DOT_SIZE / 2);
	lv_obj_remove_flag(dot, LV_OBJ_FLAG_HIDDEN);
	printk("touch %d,%d\n", (int)point.x, (int)point.y);
}
```

In browser terms it's one handler for `pointerdown`, `pointermove` and `pointerup`, switching on `event.type`.
`lv_indev_get_point()` is `event.clientX/clientY`, except that C can't return two values, so it fills a struct I pass
by address (`&point`). `LV_OBJ_FLAG_HIDDEN` is `hidden`/`display: none`, and `lv_obj_set_pos()` is `left`/`top`
of an absolutely positioned element. The `printk()` line is the "console prints the coordinates" part of the guide.

**3. TODO 3.2** (`src/main.c`, `create_hello_screen()`): register the callback on the screen.

```c
	/* TODO 3.2 (done): call touch_cb for finger down, moving and up. */
	lv_obj_add_event_cb(screen, touch_cb, LV_EVENT_PRESSED, NULL);
	lv_obj_add_event_cb(screen, touch_cb, LV_EVENT_PRESSING, NULL);
	lv_obj_add_event_cb(screen, touch_cb, LV_EVENT_RELEASED, NULL);
```

`screen.addEventListener(type, touchCb)` three times. The last argument, `NULL`, is user data handed back to the
callback (`lv_event_get_user_data()`), like a closure's captured variable; nothing needed here. The dot itself has
`LV_OBJ_FLAG_CLICKABLE` removed in the organisers' code, so presses under it still reach the screen, like
`pointer-events: none`.

**4. Build** (first build of the step: `-p`) **and flash:**

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/step.py build 3 -p -- -DCONFIG_HACKTOR_SCREENSHOT=y
python3 -I scripts/step.py flash 3 /dev/cu.usbmodem14201
```

Exit 0, no compiler warnings, so no more "`touch_cb` defined but not used". The only warning is CMake's "Multiple
sysroot candidates found", which every pristine build prints (step 2's too); harmless. I2C, the input subsystem and
the touch driver add 14 KB of RAM over step 2 (`dram0_0_seg` 152496 → 166800 B):

```text
           FLASH:      455840 B    8388352 B      5.43%
     dram0_0_seg:      166800 B     399108 B     41.79%
```

Flash: "Wrote 455840 bytes at 0x00000000 in 2.4 seconds … Hash of data verified". Smaller than my step 2 bonus
(506148 B), because the 24 and 32 px fonts aren't used any more.

**5. Check it on the watch.** The console, while I touch and drag:

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
D=~/zephyrproject/hacktor-workshop/steps/step-03
python3 -I scripts/logrun.py --dir $D/logs --step step-03-dirty console -- python scripts/shell_send.py /dev/cu.usbmodem14201 "device list"
python3 -I scripts/logrun.py --dir $D/logs --step step-03-dirty console -- python scripts/shell_send.py --wait 45 /dev/cu.usbmodem14201 ""
```

`device list` has three new devices, all READY: the I2C bus, the touch controller and LVGL's pointer:

```text
- i2c@60027000 (READY)
- cst816@15 (READY)
- pointer_chosen_zephyr_touch (READY)
```

and a drag across the lower half prints a smooth line of points:

```text
hacktor:~$ touch 117,205
hacktor:~$ touch 122,205
hacktor:~$ touch 128,204
```

The second run (`--wait 45` with an empty command: just listen) recorded 2745 points while I slid to each edge. The
extremes: left `1,104`, right `239,147`, top `153,13`, bottom `134,233`. So x runs 0-239 left to right and y top to
bottom: the display is mounted upside down (`orientation = "180"`) and LVGL turned the touch coordinates with it, as
the guide says. The screen is round, so its corners are outside the glass: the edges are where the values reach
0 and 239 (the top stops at 13, where the bezel starts). A first 40 s recording caught nothing: I wasn't touching yet.

The dot is under my finger and disappears when I lift it. **Done.** Bonus not done (count taps, or a dot whose colour
depends on the half of the screen it's in).

**6. Bonus: count the taps, and a dot that changes colour by half.** The guide offers either; I did both, in
`src/main.c`. State at the top of the file, next to `dot`:

```c
/* Bonus: the dot is orange on the left half, light blue on the right half. */
#define DOT_COLOR_LEFT  0xFF9800
#define DOT_COLOR_RIGHT 0x5AC8FA

static lv_obj_t *dot;
/* Bonus: how many times a finger came down on the screen, and where it is shown. */
static lv_obj_t *taps_label;
static unsigned int taps;
```

In `touch_cb()`, the event code read once, then two additions:

```c
	lv_event_code_t code = lv_event_get_code(event);
	...
	/* Bonus: a new finger-down is a tap. */
	if (code == LV_EVENT_PRESSED) {
		taps++;
		lv_label_set_text_fmt(taps_label, "Taps: %u", taps);
		printk("tap %u\n", taps);
	}
	...
	/* Bonus: the colour depends on the half of the screen the finger is in. */
	bool left = point.x < lv_obj_get_width(lv_screen_active()) / 2;

	lv_obj_set_style_bg_color(dot, lv_color_hex(left ? DOT_COLOR_LEFT : DOT_COLOR_RIGHT), 0);
```

and in `create_hello_screen()`, the counter's label:

```c
	/* Bonus: the tap counter, 24 px (readable at a glance), near the bottom edge. */
	taps_label = lv_label_create(screen);
	lv_label_set_text(taps_label, "Taps: 0");
	lv_obj_set_style_text_font(taps_label, &lv_font_montserrat_24, 0);
	lv_obj_set_style_text_color(taps_label, lv_color_white(), 0);
	lv_obj_align(taps_label, LV_ALIGN_BOTTOM_MID, 0, -40);
```

In JS terms: `static` variables at file level are module-level `let`s, private to this file, which keep their value
between calls of the handler. `LV_EVENT_PRESSED` comes once per finger-down (`pointerdown`), `LV_EVENT_PRESSING`
many times while it moves, so the count goes in the first. `lv_label_set_text_fmt()` is
``label.textContent = `Taps: ${taps}` `` (`%u` = unsigned integer). The label doesn't need a redraw call: LVGL marks
it dirty and redraws it on its next pass, like the browser after a DOM change. Measuring the screen
(`lv_obj_get_width()`) instead of writing 120 is `el.clientWidth / 2` instead of a magic number.

Choices, carried over from step 2's readability check (points 10-11): the counter is 24 px, white on black (21 : 1),
and 40 px up from the bottom, where the round screen is still wide enough. The two dot colours are the same pair as
there: orange 9.7 : 1 and light blue 11.1 : 1 on black, and distinguishable with red-green colour blindness. The
half of the screen is also told by position, so colour isn't the only cue.

Build (no `-p`), flash:

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/step.py build 3 -- -DCONFIG_HACKTOR_SCREENSHOT=y
python3 -I scripts/step.py flash 3 /dev/cu.usbmodem14201
```

Exit 0, no warnings. 28728 bytes more flash, for the 24 px font; RAM the same (the counter is 4 bytes):

```text
           FLASH:      484568 B    8388352 B      5.78%
     dram0_0_seg:      166808 B     399108 B     41.80%
```

Flash: "Wrote 484568 bytes at 0x00000000 in 2.7 seconds … Hash of data verified".

**The catch: opening the console restarts the watch.** My first screenshots showed "Taps: 0" after I had tapped. The
code was right: a 90 s console recording (with a small listener of mine) printed `tap 1` to `tap 19` in order, one
per finger-down, among 219 `touch x,y` lines. But every recording started with `*** Booting Zephyr OS ***`: opening
the USB serial port restarts the watch on the Mac, even with DTR and RTS held low, and a restart sets `taps` back to 0.
The organisers' `tools/screenshot.py` says so in its docstring, and has `@sleep` for exactly this: connect (and
restart), wait, then shoot. So: start it, wait for the boot, tap 5 times, and it takes the picture 50 s later:

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
D=~/zephyrproject/hacktor-workshop/steps/step-03
python3 -I scripts/logrun.py --dir $D/logs --step step-03-dirty console -- python $D/tools/screenshot.py /dev/cu.usbmodem14201 @sleep 50 @shot $D/screenshots/step03_bonus.png
```

The screenshot (`steps/step-03/screenshots/step03_bonus.png` in the steps repo): "Hello, Costi!" in white on two
lines, and "Taps: 5" below it. The dot isn't in it (no finger on the screen at that moment); I checked the colours on
the watch: orange on the left half, light blue on the right. **Bonus done.** Lesson for later steps: anything kept
only in RAM is gone after every console connection, so check it with `@sleep` in the same session, or on the watch.

### Step 4: The dial

**1. Start the step** from my step 3, the first start with the `step.py` fix (`637babe`):

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/step.py start 4
```

```text
created ~/zephyrproject/hacktor-workshop/steps/step-04 from your step-03
official changes step-03 -> step-04: 4 files taken as they are, 0 merged with yours
  you and the organisers changed the same lines; their version won there: src/main.c
TODOs of step 4:
src/watchface.c:34:	 * TODO 4.1: from polar to screen coordinates.
src/watchface.c:85:	 * TODO 4.2: draw the 60 minute marks around the edge.
Build: step.py build 4 -p   (first build of a step: -p)
```

The fix works: `step-04/` has no `NOTES.md` and no `screenshots/` from step 3. "Their version won" in `main.c` is
expected: the hello screen, the touch dot and my step 3 bonus (tap counter, two-colour dot) are gone, and `main()`
calls `watchface_create()` instead. They stay in `step-03/`.

What step 4 adds: `src/watchface.c` and `watchface.h` (the dial, with helpers `scaled()`, `place_polar()`,
`create_dot()`, `create_label()`), the new file in `CMakeLists.txt`, and `HACKTOR_STEP` defaulting to 4 in
`Kconfig`. `prj.conf` and `app.overlay` didn't change.

The two TODOs, both in `watchface.c`:

- **4.1, `place_polar()`:** turn an angle (degrees, clockwise from 12 o'clock) and a radius into `dx`, `dy` from the
  centre: `dx = radius * sin(angle)`, `dy = -radius * cos(angle)` (minus, because screen y grows downwards), with
  LVGL's integer `lv_trigo_sin()`/`lv_trigo_cos()` (results × 32768) and `scaled()` to get back to pixels. Then
  `lv_obj_align(obj, LV_ALIGN_CENTER, dx, dy)`. Until then everything piles up in the centre.
- **4.2, `create_dial()`:** 60 dots at `TICK_RADIUS` (115 px), 6° apart, `TICK_MAJOR` (9 px) every fifth minute
  and `TICK_MINOR` (3 px) otherwise.

**2. TODO 4.1** (`src/watchface.c`, `place_polar()`): from an angle and a radius to an offset from the centre.

```c
	/*
	 * TODO 4.1 (done): from polar to screen coordinates. sin gives the part to
	 * the right, cos the part up; screen y grows downwards, hence the minus.
	 */
	int32_t dx = scaled(radius, lv_trigo_sin(angle));
	int32_t dy = -scaled(radius, lv_trigo_cos(angle));

	lv_obj_align(obj, LV_ALIGN_CENTER, dx, dy);
```

In JS it would be `dx = Math.round(r * Math.sin(a * Math.PI / 180))`, and the same with `cos` and a minus for `dy`,
because y grows downwards, as in CSS. Two differences on the watch: the angle is in whole degrees, not radians, and
there is no floating point. `lv_trigo_sin(90)` returns 32767 (sin × 32768), and `scaled()` multiplies by the radius,
adds half and shifts right by 15 bits (÷ 32768), which rounds to whole pixels. Angle 0 is 12 o'clock and grows
clockwise, so sin and cos swap roles compared with school maths (0° on the right, counter-clockwise).
`lv_obj_align(..., LV_ALIGN_CENTER, dx, dy)` is the same call as in my step 2 bonus: centre, then shift.

I negate the result (`-scaled(...)`) instead of the radius (`scaled(-radius, ...)`): `scaled()` rounds half up, so
negating its input would round 12 o'clock and 6 o'clock differently, by up to a pixel.

**3. TODO 4.2** (`src/watchface.c`, `create_dial()`): sixty marks.

```c
	/* TODO 4.2 (done): 60 minute marks, 6 degrees apart; every fifth is an hour. */
	for (int minute = 0; minute < 60; minute++) {
		int32_t diameter = (minute % 5 == 0) ? TICK_MAJOR : TICK_MINOR;

		place_polar(create_dot(screen, diameter, COLOR_FG), TICK_RADIUS, minute * 6);
	}
```

`for (let minute = 0; minute < 60; minute++)` with `minute % 5 === 0 ? 9 : 3`: C reads the same here. 360° / 60 = 6°
per minute. Each dot is a separate LVGL object, like 60 absolutely positioned `<div>`s with `border-radius: 50%`.

**4. Build** (first of the step: `-p`), **flash, screenshot:**

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/step.py build 4 -p -- -DCONFIG_HACKTOR_SCREENSHOT=y
python3 -I scripts/step.py flash 4 /dev/cu.usbmodem14201
D=~/zephyrproject/hacktor-workshop/steps/step-04
mkdir -p $D/screenshots
python3 -I scripts/logrun.py --dir $D/logs --step step-04-dirty console -- python $D/tools/screenshot.py /dev/cu.usbmodem14201 app @shot $D/screenshots/step04_dial.png
```

Exit 0, no compiler warnings (only CMake's usual "Multiple sysroot candidates found"):

```text
           FLASH:      462736 B    8388352 B      5.52%
     dram0_0_seg:      166792 B     399108 B     41.79%
```

Flash: "Wrote 462736 bytes at 0x00000000 in 2.5 seconds … Hash of data verified".

The screenshot (`steps/step-04/screenshots/step04_dial.png` in the steps repo): a white ring of 60 dots near the edge,
twelve of them bigger, and 12, 3, 6, 9 inside it in 24 px, with 12 at the top. **Done** (the guide: "the dial is on
the watch, with 12 at the top"). Bonus not done (Roman numerals, coloured hour marks, lines instead of dots, or my
name under the 12).

**5. Bonus: orange hour lines and my name under the 12** (`src/watchface.c`). Of the guide's four ideas I did three
(a colour for the hour marks, lines instead of dots, my name) and skipped Roman numerals on purpose: XII, III, VI, IX
take longer to read than 12, 3, 6, 9, especially at a glance, with low vision or with dyslexia, and they are wider, so
they would crowd the edge of a 240 px round screen.

New constants at the top, next to the organisers' (the guide says that's where colours and sizes live):

```c
/* Bonus: the colours of step 2, both WCAG AAA on black (9.7:1 and 11.1:1). */
#define COLOR_HOUR   lv_color_hex(0xFF9800)
#define COLOR_NAME   lv_color_hex(0x5AC8FA)

/* Bonus: the hour marks are short radial lines instead of big dots. */
#define HOUR_LINE_INNER 105 /* from this distance from the centre ... */
#define HOUR_LINE_OUTER 118 /* ... to this one */
#define HOUR_LINE_WIDTH 4
/* Bonus: my name under the 12, this many pixels above the centre. */
#define NAME_OFFSET_Y   (-52)
```

A helper for one radial line:

```c
static void create_radial_line(lv_obj_t *parent, lv_point_precise_t points[2], int32_t inner,
			       int32_t outer, int32_t angle)
{
	int32_t centre = lv_display_get_horizontal_resolution(NULL) / 2;
	int32_t sin_a = lv_trigo_sin(angle);
	int32_t cos_a = lv_trigo_cos(angle);
	lv_obj_t *line = lv_line_create(parent);

	/* Screen coordinates; the line object sits at (0, 0), so they need no shifting. */
	points[0].x = centre + scaled(inner, sin_a);
	points[0].y = centre - scaled(inner, cos_a);
	points[1].x = centre + scaled(outer, sin_a);
	points[1].y = centre - scaled(outer, cos_a);
	lv_line_set_points(line, points, 2);

	lv_obj_set_style_line_width(line, HOUR_LINE_WIDTH, 0);
	lv_obj_set_style_line_color(line, COLOR_HOUR, 0);
	lv_obj_set_style_line_rounded(line, true, 0);
	lv_obj_set_pos(line, 0, 0);
}
```

and in `create_dial()`, hours get a line, the other minutes keep their dot, and the name goes under the 12:

```c
	/* static: the points must live as long as the lines (see create_radial_line). */
	static lv_point_precise_t hour_lines[12][2];

	/* TODO 4.2 (done): 60 minute marks, 6 degrees apart; every fifth is an hour. */
	for (int minute = 0; minute < 60; minute++) {
		if (minute % 5 == 0) {
			/* Bonus: an orange line instead of a big white dot. */
			create_radial_line(screen, hour_lines[minute / 5], HOUR_LINE_INNER,
					   HOUR_LINE_OUTER, minute * 6);
			continue;
		}
		place_polar(create_dot(screen, TICK_MINOR, COLOR_FG), TICK_RADIUS, minute * 6);
	}
	...
	/* Bonus: my name under the 12. */
	lv_obj_align(create_label(screen, &lv_font_montserrat_24, COLOR_NAME, CONFIG_HACKTOR_OWNER),
		     LV_ALIGN_CENTER, 0, NAME_OFFSET_Y);
```

The one trap, and the biggest difference from JS: **`lv_line_set_points()` keeps a pointer to the array, it doesn't
copy it.** In JS an array lives as long as something refers to it; in C a local array disappears when the function
returns, and the line would then draw from whatever reuses that memory. So the 12 pairs of points are `static`: one
block of memory for the whole run of the program (24 points × 8 bytes = the 192 bytes `dram0_0_seg` grew by). The
line itself is like an SVG `<line x1 y1 x2 y2 stroke-linecap="round">` inside an `<svg>` the size of the screen,
which is why its points are screen coordinates and the object sits at (0, 0). `CONFIG_LV_USE_LINE=y` was already in
`prj.conf`.

Accessibility, as in steps 2 and 3: orange and light blue are 9.7 : 1 and 11.1 : 1 on black (WCAG AAA) and stay
distinguishable with red-green colour blindness. The hour marks don't rely on colour: they are also a different
shape (13 px lines against 3 px dots). The name is 24 px, the size the step 2 check settled on.

Build (no `-p`), flash, screenshot:

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/step.py build 4 -- -DCONFIG_HACKTOR_SCREENSHOT=y
python3 -I scripts/step.py flash 4 /dev/cu.usbmodem14201
D=~/zephyrproject/hacktor-workshop/steps/step-04
python3 -I scripts/logrun.py --dir $D/logs --step step-04-dirty console -- python $D/tools/screenshot.py /dev/cu.usbmodem14201 @shot $D/screenshots/step04_bonus.png
```

Exit 0, no compiler warnings:

```text
           FLASH:      462736 B    8388352 B      5.52%
     dram0_0_seg:      166984 B     399108 B     41.84%
```

Flash: "Wrote 462736 bytes at 0x00000000 in 2.5 seconds … Hash of data verified". The image is the same size to the
byte as without the bonus, probably alignment padding; the screenshot shows the new code is running.

The screenshot (`steps/step-04/screenshots/step04_bonus.png` in the steps repo): twelve orange radial lines at the
hours, white minute dots between them, 12, 3, 6, 9 in white, and "Costi" in light blue under the 12. **Bonus done.**

### Step 5: The hands

**1. Start the step** from my step 4:

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/step.py start 5
```

```text
created ~/zephyrproject/hacktor-workshop/steps/step-05 from your step-04
official changes step-04 -> step-05: 5 files taken as they are, 0 merged with yours
  you and the organisers changed the same lines; their version won there: src/watchface.c
TODOs of step 5:
src/watchface.c:294:	 * TODO 5.1: turn the time into three angles.
src/watchface.c:334:	 * TODO 5.3: show the date, for example "Sat 12 Dec".
src/watchface.c:375:	 * TODO 5.2: the hands are drawn once and then stand still. Make LVGL
Build: step.py build 5 -p   (first build of a step: -p)
```

**"Their version won" left a broken `watchface.c` this time.** Their version won only in the hunks where we both
changed lines. My step 4 bonus also added lines nobody else touched, and those stayed: `create_radial_line()` and
the label with my name under the 12. But the constants they use (`COLOR_HOUR`, `COLOR_NAME`, `HOUR_LINE_*`,
`NAME_OFFSET_Y`) were in a hunk where theirs won, so they were gone: the file wouldn't have compiled. And even fixed,
it wouldn't fit step 5: the name at 52 px above the centre would overlap the new date label (46 px above), and the
hour markers take the size of the dot they land on, so they need the big hour dots my bonus replaced with lines.

So I put back the organisers' step 5 file and checked that all of `src/` now matches the tag:

```bash
cd ~/zephyrproject/hacktor-workshop
git show step-05:src/watchface.c > steps/step-05/src/watchface.c
for f in main.c clock.c clock.h display.c watchface.c; do git show step-05:src/$f | diff -q - steps/step-05/src/$f > /dev/null && echo "$f = official"; done
```

```text
main.c = official
clock.c = official
clock.h = official
display.c = official
watchface.c = official
```

The TODO line numbers move to 264, 304 and 345. My step 4 bonus stays in `step-04/`. Lesson: when a bonus adds new
code to a file the next step also changes, check the merged file before building. (A `step.py` improvement could
warn about this; not done.)

What step 5 adds:

- `src/clock.c` and `clock.h`: the time as "a known moment + `k_uptime_get()` since then". The known moment is the
  build time (`__DATE__` and `__TIME__`); step 10 replaces it with the network time.
- `CMakeLists.txt`: compiles `clock.c` and touches it on every build, so the build time is always fresh.
- `src/watchface.c`: the three hands as pictures LVGL rotates around the centre, red markers that travel along the
  dots, the date label, and two empty timer callbacks.

The three TODOs, all in `watchface.c`:

- **5.1, `update_hands()`:** milliseconds since midnight → three angles in tenths of a degree (3600 = a full turn).
  Seconds: `(ms % 60000) * 3 / 50`; minutes and hours the same way, with fractions simplified so nothing overflows
  32 bits.
- **5.2, `watchface_create()`:** two LVGL timers, like `setInterval`: the hands every 33 ms, the date every second.
- **5.3, `update_date()`:** write "Sat 12 Dec" into the date label.

**2. TODO 5.1** (`src/watchface.c`, `update_hands()`): milliseconds since midnight → three angles.

```c
	/*
	 * TODO 5.1 (done): three angles in tenths of a degree (3600 = a full turn).
	 * Each is "how far into the hand's turn" times 3600 / (length of the turn),
	 * with the fraction simplified so the product stays far below 2^32:
	 *   second: 3600 / 60000    = 3 / 50   (largest product 59999 * 3)
	 *   minute: 3600 / 3600000  = 1 / 1000
	 *   hour:   3600 / 43200000 = 1 / 12000
	 */
	const int32_t second_angle = (int32_t)((ms % 60000U) * 3U / 50U);
	const int32_t minute_angle = (int32_t)((ms % 3600000U) / 1000U);
	const int32_t hour_angle = (int32_t)((ms % 43200000U) / 12000U);
```

This is where C differs most from JS. In JS every number is a 64-bit float, so `ms * 3600 / 60000` just works up to
2^53. In C, `uint32_t` stops at 4294967295 and then **wraps around silently**, with no error: `86399999 * 3600` is
about 3.1 × 10^11, 73 times too big, and the hand would jump to a nonsense angle. Two defences: reduce first
(`ms % 60000` is at most 59999), and simplify the fraction (× 3 / 50 instead of × 3600 / 60000), so the largest
intermediate is 179997. The minute and hour fractions simplify to plain divisions. The `U` suffixes keep the maths
unsigned like `ms`; the `(int32_t)` casts say out loud that the result fits the signed type LVGL wants. Integer
division also rounds down, so the minute hand moves in 0.1° steps every second, the hour hand every 12 seconds.

**3. TODO 5.2** (`src/watchface.c`, `watchface_create()`): keep time passing.

```c
	/* TODO 5.2 (done): keep time passing, like two setInterval() calls. */
	lv_timer_create(hands_timer_cb, HANDS_PERIOD_MS, NULL);
	lv_timer_create(info_timer_cb, INFO_PERIOD_MS, NULL);
```

`setInterval(handsTimerCb, 33)` and `setInterval(infoTimerCb, 1000)`. Like in the browser, the callbacks run on one
thread, LVGL's UI thread, so they may touch LVGL objects without locks; and like `setInterval`, the period is a
target, not a promise: a slow redraw delays the next call. The hands every 33 ms is about 30 updates per second.

**4. TODO 5.3** (`src/watchface.c`, `update_date()`):

```c
	/* TODO 5.3 (done): the date, e.g. "Sat 12 Dec". month is 1..12, the array 0..11. */
	lv_label_set_text_fmt(date_label, "%s %d %s", weekday_names[now.wday], now.day,
			      month_names[now.month - 1]);
```

`` `${weekdayNames[now.wday]} ${now.day} ${monthNames[now.month - 1]}` ``. The `- 1` matters more in C: a month of
12 without it would read past the end of the array, and C doesn't check (JS would give `undefined`; C gives whatever
bytes come next, or a crash). `update_date()` returns early while the day hasn't changed, so the label is set once a
day, not every second.

**5. Build** (first of the step: `-p`), **flash, two screenshots 5 s apart:**

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/step.py build 5 -p -- -DCONFIG_HACKTOR_SCREENSHOT=y
python3 -I scripts/step.py flash 5 /dev/cu.usbmodem14201
D=~/zephyrproject/hacktor-workshop/steps/step-05
mkdir -p $D/screenshots
python3 -I scripts/logrun.py --dir $D/logs --step step-05-dirty console -- python $D/tools/screenshot.py /dev/cu.usbmodem14201 @shot $D/screenshots/step05_hands.png @sleep 5 @shot $D/screenshots/step05_hands_5s.png
```

Built at 13:35:40, exit 0, no compiler warnings. The three hand pictures (painted into RAM at start-up) cost 9 KB
of RAM over step 4:

```text
           FLASH:      463008 B    8388352 B      5.52%
     dram0_0_seg:      175744 B     399108 B     44.03%
```

Flash: "Wrote 463008 bytes at 0x00000000 in 2.5 seconds … Hash of data verified".

**6. Check it.** The screenshots (`steps/step-05/screenshots/step05_hands.png` and `step05_hands_5s.png` in the
steps repo), taken at 13:37:23 by my Mac:

- date "Sat 12 Dec", right;
- hour hand between 1 and 2, minute hand at about 35 min, red markers on the 1 o'clock dot and the minute's dot:
  1:35, the build time;
- second hand at about 36 s in the first picture and on the 9 (45 s) in the second, with its red marker following
  it: it moves.

The watch shows 13:35-ish while my Mac says 13:37: as the guide warns, the clock starts at the build time and is late
by flashing and booting. Here it's later still, because opening the console restarts the watch (step 3, point 6),
and every restart starts the clock again from the build time. Step 10 takes the real time from the network.

**Done** (the guide: "the second hand sweeps around the dial and the date is right"). Bonus not done (a ticking
second hand, a different hand shape, or the time as digits).

**7. Bonus: a ticking second hand, the time as digits, a wider minute hand** (`src/watchface.c`). All three of the
guide's ideas. New constants next to the organisers':

```c
#define MINUTE_HAND_WIDTH  5 /* bonus: 3 -> 5, easier to see at a glance */
...
/* Bonus: the time as digits below the centre, and a second hand that ticks. */
#define DIGITS_OFFSET_Y 46 /* pixels below the centre: the date's mirror image */
#define SECOND_TICKS    1  /* 1: jump once per second, like a quartz watch; 0: sweep */
```

**Ticking**, in `update_hands()`:

```c
#if SECOND_TICKS
	/* Bonus: whole seconds only, 60 tenths of a degree (6 degrees) each. */
	const int32_t second_angle = (int32_t)((ms % 60000U) / 1000U * 60U);
#else
	const int32_t second_angle = (int32_t)((ms % 60000U) * 3U / 50U);
#endif
```

Divide first, then multiply: integer division throws the milliseconds away (`48750 / 1000` is 48), so the angle only
takes 60 values. That's `Math.floor(ms % 60000 / 1000) * 60` in JS; in C the floor comes free with integer
division. `#if` is decided by the compiler, not at run time: like a build-time flag in a bundler, the unused line
isn't in the firmware at all. The 33 ms timer still runs, but LVGL redraws a hand only when its angle changes, so
the second hand now costs one redraw per second instead of thirty.

**Digits**: a label made in `create_readouts()`, before `create_hands()`, so the hands pass over it (later LVGL
objects are drawn on top, like later siblings in the DOM without `z-index`):

```c
	/* Bonus: created before the hands, so the hands pass over the digits, not under. */
	digits_label = create_label(screen, &lv_font_montserrat_24, COLOR_INFO, "");
	lv_obj_align(digits_label, LV_ALIGN_CENTER, 0, DIGITS_OFFSET_Y);
```

and a function the 1 s timer calls (plus `watchface_update()`, for the first frame):

```c
/* Bonus: "13:35" below the centre, rewritten only when the minute changes. */
static void update_digits(void)
{
	struct clock_time now;

	clock_get(&now);
	if (now.minute == shown_minute) {
		return;
	}
	shown_minute = now.minute;

	lv_label_set_text_fmt(digits_label, "%02d:%02d", now.hour, now.minute);
}
```

`%02d` is `String(n).padStart(2, "0")`. The early return copies `update_date()`: setting a label's text marks it
for redrawing even when the text is the same, so it's set once a minute, not every second.

**Wider minute hand**: only the constant. `paint_hand()` paints the picture from it at start-up, so the hand's image
grows from 7 × 103 to 9 × 103 pixels, 4 bytes each: the 824 bytes `dram0_0_seg` grew by.

Accessibility, the reason for two of the three: digits are faster to read than hands for many people, and exact
(no guessing between minute dots); a 5 px minute hand is easier to tell apart from the 2 px second hand and to see
at a glance. The digits are 24 px (step 2's size) in the organisers' `COLOR_INFO` grey `#C0C0C0`, 11.5 : 1 on black
(WCAG AAA). One gap I left: the organisers' date is 14 px, small by the step 2 check.

Build (no `-p`), flash, two screenshots:

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/step.py build 5 -- -DCONFIG_HACKTOR_SCREENSHOT=y
python3 -I scripts/step.py flash 5 /dev/cu.usbmodem14201
D=~/zephyrproject/hacktor-workshop/steps/step-05
python3 -I scripts/logrun.py --dir $D/logs --step step-05-dirty console -- python $D/tools/screenshot.py /dev/cu.usbmodem14201 @shot $D/screenshots/step05_bonus.png @sleep 2 @shot $D/screenshots/step05_bonus_2s.png
```

Built at 14:05:19, exit 0, no compiler warnings:

```text
           FLASH:      463024 B    8388352 B      5.52%
     dram0_0_seg:      176568 B     399108 B     44.24%
```

Flash: "Wrote 463024 bytes at 0x00000000 in 2.5 seconds … Hash of data verified".

The screenshots (`steps/step-05/screenshots/step05_bonus.png` and `step05_bonus_2s.png` in the steps repo): "14:05"
below the centre, matching the hands (hour hand just past 2, minute hand on the 1), the thicker minute hand, and the
second hand at about 48 s, then 53 s. In both it points exactly at a minute dot, under its red marker, where a
ticking hand stops; a sweeping one would usually be caught between dots. **Bonus done.**

### Step 6: Battery

**1. Start the step** from my step 5, the first start with the "part yours, part theirs" warning (`b1dca33`):

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/step.py start 6
```

```text
created ~/zephyrproject/hacktor-workshop/steps/step-06 from your step-05
official changes step-05 -> step-06: 7 files taken as they are, 0 merged with yours
  you and the organisers changed the same lines; their version won there: src/watchface.c
  WARNING: src/watchface.c is part yours, part theirs. Their version won where you both changed lines, but your other edits there were kept, and they may no longer build or fit (for example code whose #defines were in a part where theirs won). Compare it with the official file:
    git -C ~/zephyrproject/hacktor-workshop show step-06:src/watchface.c | diff - ~/zephyrproject/hacktor-workshop/steps/step-06/src/watchface.c
  and to take the official file whole:
    git -C ~/zephyrproject/hacktor-workshop show step-06:src/watchface.c > ~/zephyrproject/hacktor-workshop/steps/step-06/src/watchface.c
TODOs of step 6:
src/battery.c:52:	 * TODO 6.1: ask the fuel gauge how full the battery is.
src/watchface.c:386:	 * TODO 6.2: show the battery level.
Build: step.py build 6 -p   (first build of a step: -p)
```

The warning did its job on its first run. The diff it suggests showed what of my step 5 bonus survived in
`watchface.c`:

- `MINUTE_HAND_WIDTH 5`: self-contained, still works. **Kept**, it was an accessibility choice.
- `digits_label` and `shown_minute`: the code that used them (`update_digits()`, the label in `create_readouts()`)
  was in parts where theirs won, so they were dead, and the compiler would warn "defined but not used". **Removed.**

After that, `watchface.c` differs from the official file in that one line, and the rest of `src/` matches the tag:

```bash
cd ~/zephyrproject/hacktor-workshop
git show step-06:src/watchface.c | diff - steps/step-06/src/watchface.c
```

```text
30c30
< #define MINUTE_HAND_WIDTH  3
---
> #define MINUTE_HAND_WIDTH  5 /* bonus: 3 -> 5, easier to see at a glance */
```

The ticking second hand and the digits stay in `step-05/`.

What step 6 adds:

- `app.overlay`: the MAX17048 fuel gauge at I2C address 0x36 (deferred init: it sits on the 3V3_2 rail), and the
  charger's status pin, GPIO 21, active-low, declared as a `gpio-keys` input.
- `prj.conf`: `CONFIG_FUEL_GAUGE` and `CONFIG_MAX17048`.
- `src/battery.c`: starts the gauge, reads the charger pin.
- `src/watchface.c`: a battery icon (outline, a fill bar, a bolt for charging) and a percentage, right of the centre.
- `src/main.c`: the `app` command prints the battery too.

The two TODOs:

- **6.1, `battery_read_percent()`** (`battery.c`): one call, `fuel_gauge_get_prop()` with
  `FUEL_GAUGE_RELATIVE_STATE_OF_CHARGE`. Zephyr's fuel gauge API is the same for every chip, like a browser API
  (`navigator.getBattery()`) in front of whatever hardware the laptop has.
- **6.2, `update_battery()`** (`watchface.c`): "<n>%" in the label, the fill bar as wide as the charge, blue
  normally and red when low.

**2. TODO 6.1** (`src/battery.c`, `battery_read_percent()`): ask the fuel gauge.

```c
	/* TODO 6.1 (done): one call to Zephyr's fuel gauge API, the same for every chip. */
	ret = fuel_gauge_get_prop(gauge, FUEL_GAUGE_RELATIVE_STATE_OF_CHARGE, &val);
	if (ret < 0) {
		return ret;
	}
	/* The estimate can overshoot a little on a full battery. */
	*percent = MIN(val.relative_state_of_charge, 100);
	return 0;
```

Two C habits in five lines. **Errors are return values**, not exceptions: Zephyr functions return 0 or a negative
error code (`-EIO`, `-ENODEV`, …), and the caller checks and passes it up, which in JS would be a `throw` caught
further up. **The answer comes back through a pointer**: `&val` hands the function the address of my variable to fill
in, because the return value is already taken by the error code. `val` is a `union`: one block of memory that holds
whichever property was asked for (`val.relative_state_of_charge` here, `val.voltage` for another property). `MIN()`
is Zephyr's macro for `Math.min`.

**3. TODO 6.2** (`src/watchface.c`, `update_battery()`): show it.

```c
	/* TODO 6.2 (done): the number, a bar as wide as the charge, red when low. */
	lv_label_set_text_fmt(battery_label, "%u%%", percent);
	/* 0..100 % onto 0..12 px, rounded: the outline and a 1 px gap take 4 px. */
	lv_obj_set_width(battery_fill, (percent * (BATTERY_BODY_W - 4) + 50) / 100);
	lv_obj_set_style_bg_color(battery_fill,
				  percent <= BATTERY_LOW_PERCENT ? COLOR_MARK : COLOR_CHARGE, 0);
```

`%%` is a literal `%` in a format string, since `%` starts a placeholder. The bar is `Math.round(percent * 12 / 100)`
in integer maths: multiply first (dividing first would give 0 for anything under 100 %), and `+ 50` before `/ 100`
rounds to the nearest pixel. Like in step 5's `update_date()`, the organisers' code above returns early while the
percentage hasn't changed, so the label is only rewritten when the number changes.

**4. Build** (first of the step: `-p`), **flash, screenshot, console:**

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/step.py build 6 -p -- -DCONFIG_HACKTOR_SCREENSHOT=y
python3 -I scripts/step.py flash 6 /dev/cu.usbmodem14201
D=~/zephyrproject/hacktor-workshop/steps/step-06
mkdir -p $D/screenshots
python3 -I scripts/logrun.py --dir $D/logs --step step-06-dirty console -- python $D/tools/screenshot.py /dev/cu.usbmodem14201 @sleep 3 @shot $D/screenshots/step06_battery.png
python3 -I scripts/logrun.py --dir $D/logs --step step-06-dirty console -- python scripts/shell_send.py --boot 4 /dev/cu.usbmodem14201 app "device list"
```

Exit 0, no compiler warnings:

```text
           FLASH:      463760 B    8388352 B      5.53%
     dram0_0_seg:      176736 B     399108 B     44.28%
```

Flash: "Wrote 463760 bytes at 0x00000000 in 2.9 seconds … Hash of data verified". (`@sleep 3` before the screenshot:
the watch restarts when the port opens, and the gauge needs a moment before its first reading.)

**5. Check it.** The console:

```text
owner:   Costi (step 6)
display: on
battery: 96%
- max17048@36 (READY)
  DT node labels: fuel_gauge
- charger_inputs (READY)
```

The screenshot (`steps/step-06/screenshots/step06_battery.png` in the steps repo): right of the centre, a battery
icon with a blue bar almost to the end, and "96%", the same value as the `app` command. The fuel gauge and the
charger input are READY.

**Not seen yet: the bolt.** The watch was on USB, but the charger's status pin said "not charging", so no bolt and
no ", charging" in `app`. Most likely the charger had stopped because the battery is full: 96 % is the gauge's
estimate, and a charger stops near full. To check later: unplug the watch until the battery drops a few percent,
plug it back in, and the white bolt should appear in the icon (no console needed, it's on the screen).

**Done**, except the bolt check. Bonus not done (the voltage in `app`, or a blinking icon below 10 %).

**6. Bonus: the voltage in `app`, a blinking icon below 10 %, and a way to test it.** Both of the guide's ideas, and
a shell command to check the second without draining the battery.

**Voltage**, in `src/battery.c`: the same API as TODO 6.1, another property.

```c
/* Bonus: the same API, another property. The driver answers in microvolts. */
int battery_read_voltage_mv(int *mv)
{
	union fuel_gauge_prop_val val;
	int ret;

	if (!gauge_ready) {
		return -ENODEV;
	}
	ret = fuel_gauge_get_prop(gauge, FUEL_GAUGE_VOLTAGE, &val);
	if (ret < 0) {
		return ret;
	}
	*mv = val.voltage / 1000;
	return 0;
}
```

and in `cmd_app()` in `src/main.c`, printed as volts with three decimals. There is no `%f` worth using here (printing
floats costs flash), so it's integer division and remainder: `4158 / 1000` = 4, `4158 % 1000` = 158, `%03d` pads it:

```c
	/* Bonus: the voltage, from the same fuel gauge API. */
	int mv;

	if (battery_read_voltage_mv(&mv) == 0) {
		shell_print(sh, "voltage: %d.%03d V", mv / 1000, mv % 1000);
	}
```

**Testing the low level without an empty battery**: a shell command in `battery.c`. `battery_test 7` makes
`battery_read_percent()` answer 7 until `battery_test off`; `app` marks it "(test value)" so it can't be mistaken for
a real reading.

```c
static atomic_t test_percent = ATOMIC_INIT(-1);
...
	if (atomic_get(&test_percent) >= 0) {
		*percent = (uint8_t)atomic_get(&test_percent);
		return 0;
	}
...
SHELL_CMD_ARG_REGISTER(battery_test, NULL, "Pretend a battery level: <0-100|off>", cmd_battery_test,
		       2, 0);
```

`atomic_t` because two threads touch the value: the shell thread writes it, the UI thread reads it. JS never needs
this (one thread, no shared memory unless you ask for `SharedArrayBuffer` and `Atomics`, which is the same idea).
`SHELL_CMD_ARG_REGISTER(..., 2, 0)`: exactly two words (the command and its argument), so `argv[1]` always exists.

**Blink**, in `src/watchface.c`: the icon is kept in a static, and a third LVGL timer toggles its opacity every
500 ms while the level is below 10 %:

```c
/* Bonus: below this level the icon blinks, once a second (WCAG: under 3 flashes/s). */
#define BATTERY_BLINK_PERCENT   10
#define BATTERY_BLINK_MS        500 /* half a blink: on 500 ms, off 500 ms */
...
static void blink_timer_cb(lv_timer_t *timer)
{
	ARG_UNUSED(timer);

	if (shown_percent >= 0 && shown_percent < BATTERY_BLINK_PERCENT) {
		lv_obj_set_style_opa(battery_icon,
				     lv_obj_get_style_opa(battery_icon, 0) == LV_OPA_TRANSP
					     ? LV_OPA_COVER
					     : LV_OPA_TRANSP,
				     0);
	} else {
		lv_obj_set_style_opa(battery_icon, LV_OPA_COVER, 0);
	}
}
```

Opacity rather than `LV_OBJ_FLAG_HIDDEN`, like `visibility: hidden` rather than `display: none`: the icon keeps its
place in the row, so the number next to it doesn't jump left and right. In LVGL, `opa` isn't an inherited style, but
drawing multiplies the opacity of every parent (`lv_obj_get_style_opa_recursive()`), so the outline, the bar and the
bolt inside the icon fade with it, like CSS `opacity` on a parent.

Accessibility:

- Only the icon blinks; the number stays, so the level can always be read.
- One flash per second, far below WCAG's limit of three flashes per second (2.3.1), and small: no seizure risk.
- Low battery is told three ways: the number, the red bar, and the blink, so it doesn't rest on telling red from
  blue. The organisers' blue `#008CFF` and red `#FF0000` are 6.2 : 1 and 5.3 : 1 on black, above the 3 : 1 that
  WCAG asks of graphics.

Build (no `-p`), flash, then the console and screenshots:

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/step.py build 6 -- -DCONFIG_HACKTOR_SCREENSHOT=y
python3 -I scripts/step.py flash 6 /dev/cu.usbmodem14201
D=~/zephyrproject/hacktor-workshop/steps/step-06
python3 -I scripts/logrun.py --dir $D/logs --step step-06-dirty console -- python scripts/shell_send.py --boot 4 /dev/cu.usbmodem14201 app "battery_test 7" app "battery_test 150" "battery_test off" app
python3 -I scripts/logrun.py --dir $D/logs --step step-06-dirty console -- python $D/tools/screenshot.py /dev/cu.usbmodem14201 "battery_test 7" @sleep 11 @shot $D/screenshots/step06_low_on.png
```

Exit 0, no compiler warnings:

```text
           FLASH:      463996 B    8388352 B      5.53%
     dram0_0_seg:      176736 B     399108 B     44.28%
```

Flash: "Wrote 463996 bytes at 0x00000000 in 2.5 seconds … Hash of data verified". The console:

```text
battery: 96%
voltage: 4.158 V
hacktor:~$ battery_test 7
battery: pretending 7% (the watch face follows within 10 s)
battery: 7% (test value)
voltage: 4.158 V
hacktor:~$ battery_test 150
usage: battery_test <0-100|off>
hacktor:~$ battery_test off
battery: the fuel gauge again
battery: 96%
voltage: 4.160 V
```

4.16 V at 96 % fits a full lithium cell on USB (they top out at 4.2 V), which also fits the charger having stopped
(point 5). The test value changes the percentage, not the voltage, which comes straight from the chip.

Screenshots (`steps/step-06/screenshots/` in the steps repo): `step06_low_on.png` shows the icon with a 1 px red bar
and "7%"; `step06_low_off.png` the other half of the blink, with the icon gone and "7%" in the same place.

Catching the "off" half took a second try: my first three screenshots all showed the icon. The `shot` command
blocks the UI thread while it dumps the screen, so shots taken at the same spacing kept landing on the same half of
the blink. Different `@sleep`s between five shots gave two with the icon off and three with it on. **Bonus done.**

**7. The bolt, seen; and a test level I forgot to switch off.** To see the bolt I unplugged the watch, meaning to let
the battery drop. The face showed 7 % with the icon blinking, with and without the cable: the `battery_test 7` from
point 6 was still on. It lives in RAM and only a restart clears it, and nothing had restarted the watch since:
unplugging doesn't, the battery keeps it running. (The test level only changes the number on the face, not the
battery or the charger.) So: cable back in, and the console, which restarts the watch anyway:

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
D=~/zephyrproject/hacktor-workshop/steps/step-06
python3 -I scripts/logrun.py --dir $D/logs --step step-06-dirty console -- python scripts/shell_send.py --boot 5 /dev/cu.usbmodem14201 "battery_test off" app
python3 -I scripts/logrun.py --dir $D/logs --step step-06-dirty console -- python $D/tools/screenshot.py /dev/cu.usbmodem14201 @sleep 3 @shot $D/screenshots/step06_charging.png
```

```text
battery_test off
battery: the fuel gauge again
battery: 95%, charging
voltage: 4.200 V
```

Unplugging and plugging back in was enough: the charger started a new cycle, at 4.200 V, the top of a lithium cell's
charge. The screenshot (`steps/step-06/screenshots/step06_charging.png` in the steps repo) shows the white bolt in
the battery icon next to "95%". So point 5's guess was right: the charger had simply finished. **Step 6 done,
including the bolt.**

Lesson: a test override must be switched off at the end of the test, in the same command list
(`... "battery_test 7" @sleep 11 @shot ... "battery_test off"`), or it outlives the test.

### Step 7: Steps

**1. Start the step** from my step 6:

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/step.py start 7
```

```text
created ~/zephyrproject/hacktor-workshop/steps/step-07 from your step-06
official changes step-06 -> step-07: 7 files taken as they are, 1 merged with yours
  merged with your edits: src/main.c
  you and the organisers changed the same lines; their version won there: src/battery.c, src/watchface.c
  WARNING: src/battery.c is part yours, part theirs. [...]
  WARNING: src/watchface.c is part yours, part theirs. [...]
TODOs of step 7:
src/imu.c:59:		 * TODO 7.2: two more register writes switch the step counter on.
src/imu.c:75:	 * TODO 7.1: check that the chip is there and is the one we expect.
src/imu.c:108:	 * TODO 7.3: read the step count.
Build: step.py build 7 -p   (first build of a step: -p)
```

(The two WARNINGs are cut here; they print the same compare and take-whole commands as in Step 6, point 1.)

Comparing each file with the official one (`git show step-07:src/<file> | diff - steps/step-07/src/<file>`):

- `battery.c`, `battery.h`, `main.c`: my whole step 6 bonus is there (voltage, `battery_test`, "(test value)").
  "Their version won" only replaced my TODO 6.1 solution with theirs, which does the same.
- `watchface.c`: the 5 px minute hand, the blink constants, `battery_icon` and the `lv_timer_create(blink_timer_cb,
  ...)` call survived, but **`blink_timer_cb()` itself didn't**: it sat next to code where theirs won. A call to a
  function that no longer exists: the build would have failed with "undeclared". The warning pointed straight at it.

This time the bonus fits the new step (step 7 doesn't touch the battery), so I put the missing function back, copied
from `step-06/src/watchface.c`, just before the "LVGL timers run on the UI thread" comment, instead of dropping the
bonus. A first build, before the TODOs, to prove the merge is sound:

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/step.py build 7 -p -- -DCONFIG_HACKTOR_SCREENSHOT=y
```

Exit 0, no warnings (`FLASH: 464820 B`). `imu.c`, `imu.h`, `clock.c` and `display.c` match the tag.

What step 7 adds:

- `app.overlay`: the LSM6DSL accelerometer and gyroscope at I2C address 0x6A, with no Zephyr driver: the app talks
  to its registers itself.
- `src/imu.c`: register addresses and bits from the datasheet (section 9), a `setup[]` table of register writes,
  `imu_reset_steps()`, and the three TODOs.
- `src/watchface.c`: a shoe icon and the step count below the centre.

The three TODOs, all in `imu.c`, the first "talk to a chip yourself" of the workshop:

- **7.1, `imu_init()`:** read `WHO_AM_I` (register 0x0F) and check it says 0x6A: the chip is there, and it's the
  right one.
- **7.2, the `setup[]` table:** two more register writes: the accelerometer on (`CTRL1_XL`), then the embedded
  functions and the pedometer (`CTRL10_C`).
- **7.3, `imu_read_steps()`:** read the 16-bit count from two registers in one I2C transaction and put the bytes
  together, low byte first (`sys_get_le16()`).

**2. Look at the bus first**, as the guide suggests, with the shell's I2C commands (the firmware of point 1, TODOs
not done yet):

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
D=~/zephyrproject/hacktor-workshop/steps/step-07
python3 -I scripts/logrun.py --dir $D/logs --step step-07-dirty console -- python scripts/shell_send.py --boot 4 --wait 3 /dev/cu.usbmodem14201 "i2c scan i2c@60027000" "i2c read_byte i2c@60027000 0x6a 0x0f"
```

```text
hacktor:~$ i2c scan i2c@60027000
     0  1  2  3  4  5  6  7  8  9  a  b  c  d  e  f
00:             -- -- -- -- -- -- -- -- -- -- -- --
10: -- -- -- -- -- -- -- -- -- -- -- -- -- -- -- --
20: -- -- -- -- -- -- -- -- -- -- -- -- -- -- -- --
30: -- -- -- -- -- -- 36 -- -- -- -- -- -- -- -- --
40: -- -- -- -- -- -- -- -- -- -- -- -- -- -- -- --
50: -- -- -- -- -- -- -- -- 58 -- 5a -- -- -- -- --
60: -- -- -- -- -- -- -- -- -- -- 6a -- -- -- -- --
70: -- -- -- -- -- 75 -- --
5 devices found on i2c@60027000
hacktor:~$ i2c read_byte i2c@60027000 0x6a 0x0f
Output: 0x6a
```

The scan asks every address for an acknowledgement, like a ping sweep of a subnet. 0x36 is the fuel gauge of step 6,
0x6a the IMU; 0x58, 0x5a and 0x75 are other chips on the board, presumably for later steps. The touch controller
(0x15, step 3) is missing: it sleeps until touched and doesn't answer then. Register 0x0F of 0x6a reads 0x6a, the
LSM6DSL's fixed identity: TODO 7.1 will do the same in C.

**3. TODO 7.1** (`src/imu.c`, `imu_init()`): who are you?

```c
	/* TODO 7.1 (done): is a chip there, and is it the one we expect? */
	ret = i2c_reg_read_byte_dt(&imu, REG_WHO_AM_I, &id);
	if (ret < 0) {
		printk("imu: no answer at 0x%02x: %d\n", imu.addr, ret);
		return ret;
	}
	if (id != WHO_AM_I_LSM6DSL) {
		printk("imu: WHO_AM_I is 0x%02x, expected 0x%02x\n", id, WHO_AM_I_LSM6DSL);
		return -ENODEV;
	}
```

Two different failures, two messages: no answer at all (wiring, address, power) or an answer from the wrong chip.
Like checking `response.ok` and then the payload's shape before trusting a REST API.

**4. TODO 7.2** (the `setup[]` table in `imu_init()`): switch the pedometer on.

```c
		{REG_CTRL3_C, CTRL3_C_BDU | CTRL3_C_IF_INC},
		/* TODO 7.2 (done): the accelerometer first, then the pedometer that uses it. */
		{REG_CTRL1_XL, CTRL1_XL_104HZ_2G},
		{REG_CTRL10_C, CTRL10_C_FUNC_EN | CTRL10_C_PEDO_EN},
```

Configuration as data: an array of `{register, value}` objects and one loop that writes them in order, instead of
three copies of the same call. `CTRL1_XL = 0x40` is the bit pattern the datasheet gives for "104 samples per second,
±2 g"; `BIT(4) | BIT(2)` sets two flags in one byte, like `flags = PEDO | FUNC` with bitmask constants in JS. Order
matters: the pedometer reads the accelerometer, so the accelerometer goes first.

**5. TODO 7.3** (`src/imu.c`, `imu_read_steps()`): read the count.

```c
	/*
	 * TODO 7.3 (done): both bytes in one transaction, so they belong to the same
	 * count (CTRL3_C's BDU holds the pair still while it's read), low byte first.
	 */
	ret = i2c_burst_read_dt(&imu, REG_STEP_COUNTER_L, raw, sizeof(raw));
	if (ret < 0) {
		return ret;
	}
	*steps = sys_get_le16(raw);
	return 0;
```

The count is 16 bits but a register holds 8, so it's split across 0x4B (low byte) and 0x4C (high byte).
`sys_get_le16(raw)` is `raw[0] | (raw[1] << 8)`, what `new DataView(buf).getUint16(0, true)` does in JS (`true` =
little-endian). Reading both in one burst, with block data update (`BDU`) set in `CTRL3_C`, avoids a torn read:
read separately, 255 → 256 could come back as 0 or 511.

**6. Build, flash, console:**

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/step.py build 7 -- -DCONFIG_HACKTOR_SCREENSHOT=y
python3 -I scripts/step.py flash 7 /dev/cu.usbmodem14201
D=~/zephyrproject/hacktor-workshop/steps/step-07
python3 -I scripts/logrun.py --dir $D/logs --step step-07-dirty console -- python scripts/shell_send.py --boot 5 /dev/cu.usbmodem14201 app
```

Exit 0, no compiler warnings:

```text
           FLASH:      464892 B    8388352 B      5.54%
     dram0_0_seg:      176760 B     399108 B     44.29%
```

Flash: "Wrote 464892 bytes at 0x00000000 in 2.5 seconds … Hash of data verified". The console:

```text
imu: LSM6DSL ready (WHO_AM_I 0x6a)
battery: 97%
steps:   0
```

**7. Walk.** Opening the console restarts the watch, and `imu_init()` resets the count, so the screenshot was taken
in the same connection after a wait, while I walked with the watch on (cable in):

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
D=~/zephyrproject/hacktor-workshop/steps/step-07
mkdir -p $D/screenshots
python3 -I scripts/logrun.py --dir $D/logs --step step-07-dirty console -- python $D/tools/screenshot.py /dev/cu.usbmodem14201 @sleep 90 app @shot $D/screenshots/step07_steps.png
```

The screenshot (`steps/step-07/screenshots/step07_steps.png` in the steps repo) shows the shoe and **0**. A little
later the face showed **8**. The chip doesn't count the first steps one by one: it waits until it has seen a run of
steps with a walking rhythm (a debounce, set in its embedded registers), then adds them all at once. That's why
shaking it rarely fools it, and why the count can sit at 0 and then jump. My screenshot came just before the jump.

**Done** (the guide: "the count on the watch goes up as you walk around the room"), seen on the watch, not in a
screenshot. Bonus not done (distance or calories, a shell command to reset the count).

**8. Bonus: the distance, a `steps_reset` command, and a bug in the start-up reset.** Of the guide's ideas, the
distance (not calories: they need weight and pace, which the watch doesn't know) and the reset command.

- `src/imu.h`: `STEP_LENGTH_CM 70` (the guide's 0.7 m) and `imu_steps_to_m()`, multiplying in 32 bits: 65535 steps
  × 70 doesn't fit in 16.
- `src/watchface.c`: a `distance_label` centred below the steps (y +72), same font and grey as the other readouts,
  "54 m" under a kilometre and "1.3 km" from there, with integers only (no `%f`, as for the voltage in step 6). It's
  updated with the count, once a second.
- `src/main.c`: `app` prints `steps:   78 (about 0.054 km)`, and a new `steps_reset` shell command calls the
  organisers' `imu_reset_steps()`.

Accessibility: the distance has a line of its own and always carries its unit, so it can't be read as part of the
count; the unit tells "54 m" from "1.3 km", not colour or position.

**The bug.** The first test, a 100-second walk with a screenshot before and after `steps_reset`, showed 0 steps both
times. All the registers read what the code writes, and the accelerometer works (about 1 g on one axis, the watch at
rest):

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
D=~/zephyrproject/hacktor-workshop/steps/step-07
B="i2c@60027000 0x6a"
python3 -I scripts/logrun.py --dir $D/logs --step step-07-dirty console -- python scripts/shell_send.py --boot 5 --wait 1 /dev/cu.usbmodem14201 "i2c read_byte $B 0x10" "i2c read_byte $B 0x12" "i2c read_byte $B 0x19" "i2c read $B 0x28 6"
```

```text
i2c read_byte i2c@60027000 0x6a 0x10
Output: 0x40
i2c read_byte i2c@60027000 0x6a 0x12
Output: 0x44
i2c read_byte i2c@60027000 0x6a 0x19
Output: 0x14
i2c read i2c@60027000 0x6a 0x28 6
00000000: 50 00 51 ff ca c0                                |P.Q...           |
```

`CTRL1_XL` 0x40, `CTRL3_C` 0x44 (BDU | IF_INC), `CTRL10_C` 0x14 (FUNC_EN | PEDO_EN): as set. The last line is X, Y
and Z, two bytes each, low byte first: Z = 0xC0CA = −16182 × 0.061 mg ≈ −0.99 g, gravity. So a walk with the count
printed every 10 s, and a reset at the end:

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
D=~/zephyrproject/hacktor-workshop/steps/step-07
python3 -I scripts/logrun.py --dir $D/logs --step step-07-dirty console -- python scripts/shell_send.py --boot 5 --wait 10 /dev/cu.usbmodem14201 app app app app app app app app app app app app steps_reset app
```

Twelve times `steps:   0` in two minutes of walking, then `steps_reset`, and 10 s later `steps:   11`. The chip
counts, but only after a reset made while it was already running. `imu_init()` makes its reset a fraction of a
millisecond after switching the accelerometer on; that one sometimes doesn't take (in point 7 the same code did count
8: a race, not a constant failure). Fix, in the organisers' `imu_init()`, with a comment: `k_msleep(100);` before
`(void)imu_reset_steps();`, a few cycles of the embedded functions, which run at 26 Hz. The same walk with the fix
(nine `app`s, then `steps_reset app`):

```text
imu: LSM6DSL ready (WHO_AM_I 0x6a)
steps:   0 (about 0.000 km)
steps:   0 (about 0.000 km)
steps:   11 (about 0.007 km)
steps:   22 (about 0.015 km)
steps:   32 (about 0.022 km)
steps:   42 (about 0.029 km)
steps:   52 (about 0.036 km)
steps:   65 (about 0.045 km)
steps:   78 (about 0.054 km)
steps_reset
steps: reset to 0
steps:   2 (about 0.001 km)
```

Counting from the start, about one step a second while walking in place; the first 11 arrive together (the chip's
debounce, point 7); the reset brings it back to 0. One good run after a fix for a race isn't proof, but it's the
first time it counted from start-up while I watched it, and the cause fits what the logs show.

Build: no warnings, `FLASH: 465032 B`. Screenshots (`steps/step-07/screenshots/` in the steps repo):
`step07_bonus.png` shows the new distance line, "0 m", from the first test, before the fix; no screenshot with a
real distance.

The JS view: a reset fired right after `start()` of something asynchronous, before it's actually running, and
silently lost; the fix is to wait for "ready", here crudely with a fixed wait instead of an event.

### Step 8: Sleep and wake

**1. Start the step** from my step 7:

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/step.py start 8
```

```text
created ~/zephyrproject/hacktor-workshop/steps/step-08 from your step-07
official changes step-07 -> step-08: 5 files taken as they are, 1 merged with yours
  merged with your edits: src/main.c
  you and the organisers changed the same lines; their version won there: src/imu.c, src/imu.h
  WARNING: src/imu.c is part yours, part theirs. [...]
TODOs of step 8:
src/power.c:37:	 * TODO 8.1: decide whether this event should wake the display.
src/power.c:120:		 * TODO 8.2: the display is on, and left_ms says for how long.
Build: step.py build 8 -p   (first build of a step: -p)
```

Comparing each file with the official one (`git show step-08:src/<file> | diff - steps/step-08/src/<file>`):

- `imu.c`: my step 7 fix (`k_msleep(100)` before the start-up reset) is still there, on top of their new wake-up
  code. Fine.
- `main.c`, `watchface.c`, `battery.c`, `battery.h`: my bonuses of steps 5-7, whole.
- **`imu.h`: no warning, and that's the trap.** The organisers added their two new functions on exactly the lines
  where my step 7 bonus had put `STEP_LENGTH_CM` and `imu_steps_to_m()`. Theirs won, and nothing of mine was left in
  the file, so `step.py` saw "same as theirs" and stayed quiet. But `main.c` and `watchface.c` still call
  `imu_steps_to_m()`: the build would have failed with an implicit declaration. A warning covers "part yours, part
  theirs"; it doesn't cover "all yours lost".

I put the block back at the end of `imu.h`, before `#endif`. A first build, before the TODOs:

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/step.py build 8 -p -- -DCONFIG_HACKTOR_SCREENSHOT=y
```

Exit 0, no warnings (`FLASH: 465076 B`).

What step 8 adds:

- `app.overlay`: the IMU's two interrupt lines (GPIO 17 and 14) as extra "buttons" that send `INPUT_KEY_WAKEUP`.
- `src/imu.c`: the IMU's wake-up interrupt, fired by a wrist movement over a threshold (`WAKE_UP_THS`, default 6 ×
  31 mg), with a 2 s cooldown, and `imu_set_wake_threshold()`.
- `src/power.c` (new): decides when the display is on; `main()` now ends in `power_run()`, which never returns.

Two threads now: Zephyr's input thread calls `input_cb()` for every button, touch and IMU event, and must be quick;
the main thread runs the power loop, asleep most of the time. They meet at a semaphore: `k_sem_take()` sleeps until
another thread calls `k_sem_give()` or a timeout runs out. The nearest JS picture: `await` on a promise that an event
handler resolves, raced against a `setTimeout`, except that a sleeping thread really uses no processor time.

The two TODOs, both in `power.c`:

- **8.1, `input_cb()`:** set a flag for the kind of input (`wake_pending` for BOOT and touch, `imu_irq_pending` for
  the IMU, which the loop must question over I2C before trusting it) and give the semaphore.
- **8.2, `power_run()`:** with the display on, switch it off when the 30 s are up, or else wait on the semaphore for
  the time left and restart the 30 s after a real input.

**2. TODO 8.1** (`src/power.c`, `input_cb()`): notice the user.

```c
	switch (evt->code) {
	case INPUT_KEY_0:     /* the BOOT button */
	case INPUT_BTN_TOUCH: /* a finger on the screen */
		atomic_set(&wake_pending, 1);
		break;
	case INPUT_KEY_WAKEUP: /* the IMU interrupt lines */
		atomic_set(&imu_irq_pending, 1);
		break;
	default:
		return;
	}
	k_sem_give(&wake_sem);
```

Like a DOM event handler that only records what happened and schedules the work: it runs on Zephyr's input thread,
so it must be quick. The IMU gets its own flag because the power loop has to ask the chip over I2C (too slow for the
callback) whether it's a new wrist movement or a repeat within the 2 s cooldown. Two `case` labels in a row share
one body, as in JS.

**3. TODO 8.2** (`src/power.c`, `power_run()`): wait, with a deadline.

```c
		if (left_ms <= 0) {
			display_sleep();
			continue;
		}
		if (k_sem_take(&wake_sem, K_MSEC(left_ms)) == 0 && wake_requested()) {
			stay_awake_for(DISPLAY_TIMEOUT_MS);
		}
```

`k_sem_take(..., K_MSEC(left_ms))` is `Promise.race([inputEvent, timeout(left_ms)])`, with 0 for "the input won".
When the time runs out the loop comes round again with `left_ms <= 0` and switches the display off; after an input
that isn't a real wake (an IMU repeat), it just waits for what's left.

**4. Build, flash, timeout:**

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/step.py build 8 -- -DCONFIG_HACKTOR_SCREENSHOT=y
python3 -I scripts/step.py flash 8 /dev/cu.usbmodem14201
D=~/zephyrproject/hacktor-workshop/steps/step-08
python3 -I scripts/logrun.py --dir $D/logs --step step-08-dirty console -- python scripts/shell_send.py --boot 5 --wait 20 /dev/cu.usbmodem14201 "kernel uptime" app "kernel uptime" app "kernel uptime" app
```

No compiler warnings (`FLASH: 465076 B`, `dram0_0_seg: 176944 B`, 44.33 %). The watch lay untouched on the desk;
typing at the console isn't an input event, so it doesn't wake the display:

```text
imu: LSM6DSL ready (WHO_AM_I 0x00)
Uptime: 5076 ms
display: on
Uptime: 45296 ms
display: off
Uptime: 85446 ms
display: off
```

On at 5 s, off at 45 s: the 30 s timeout works.

**5. A misleading log line, and the three ways back.** `WHO_AM_I 0x00`, after 0x6a all through step 7? The check
itself still runs and passes (my TODO 7.1, replaced by the organisers' own version of it). But their new
step 8 code reads `WAKE_UP_SRC` into the same `id` variable, to clear a pending interrupt, and then the "ready" line
prints `id`: the wake-up source under the name `WHO_AM_I`. Fix: the read goes into its own `wake_src` variable, with
a comment. After it:

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/step.py build 8 -- -DCONFIG_HACKTOR_SCREENSHOT=y
python3 -I scripts/step.py flash 8 /dev/cu.usbmodem14201
D=~/zephyrproject/hacktor-workshop/steps/step-08
python3 -I scripts/logrun.py --dir $D/logs --step step-08-dirty console -- python scripts/shell_send.py --boot 5 /dev/cu.usbmodem14201 app
```

```text
imu: LSM6DSL ready (WHO_AM_I 0x6a)
display: on
```

Then, without the console (it would restart the watch), each way back, letting the display go dark in between:
**BOOT, a touch and raising the wrist each brought the display back.** Done (the guide: "the display goes dark 30
seconds after you last touched the watch, and each of the three ways brings it back"). No screenshots: a dark
display has nothing to show, and taking one over the console restarts the watch.

**6. Bonus: a `wake_threshold` command, and two wrong fixes undone.** The guide's idea: a shell command to try
wake thresholds without reflashing.

- `src/imu.c`/`imu.h`: `imu_get_wake_threshold()` reads the value back from the chip (bits 5..0 of `WAKE_UP_THS`),
  and two counters (`atomic_t`: the main thread writes, the shell reads) count every IMU interrupt ("movements") and
  the ones that woke the display (not within the 2 s cooldown), whether the display was on or off.
- `src/main.c`: `wake_threshold` shows the value and the counters; `wake_threshold 12` sets it until the next
  restart. `strtol()` with an end pointer, so `12x` is refused along with 0 and 64. One step is 31.25 mg (1/64 of
  the ±2 g range), printed as whole milligrams.

```text
wake_threshold
wake threshold: 6 (187 mg)
since start-up: 0 movements, 0 wakes
wake_threshold 0
usage: wake_threshold [1-63]
wake_threshold 64
usage: wake_threshold [1-63]
wake_threshold 12x
usage: wake_threshold [1-63]
wake_threshold 12
wake threshold: 12 (375 mg)
since start-up: 0 movements, 0 wakes
```

**The wrong turns.** A first tuning run, four thresholds for 30 s each, counted 0 movements everywhere, even at 2
(62 mg): I was moving the watch slowly. The wake-up detector doesn't see position, only change, and by default it
compares neighbouring samples, 10 ms apart: a slow movement barely changes anything in 10 ms. A rerun with brisk
movements still counted few, and I went looking for a bug:

1. Theory: the IMU pulse is shorter than the 30 ms after which `gpio-keys` looks at the pin again (its debounce), so
   most pulses vanish. "Fix": latched interrupts (`TAP_CFG` bit 0, `LIR`). Afterwards raising the wrist didn't wake
   the display at all.
2. Theory: neighbouring samples only catch jolts. "Fix": wake-up on a high-pass filter at ~0.26 Hz (`TAP_CFG` bit 4,
   `SLOPE_FDS`, and `CTRL8_XL` = 0x60). Afterwards even shaking didn't wake it, although the registers read exactly
   what I had written and nothing was stuck (both interrupt pins low, `WAKE_UP_SRC` 0).

Then a measurement instead of a third theory: one console session, the same movement throughout (a brisk raise or a
shake every 2-3 s), and the three settings switched by writing the registers from the shell, no reflashing:

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
D=~/zephyrproject/hacktor-workshop/steps/step-08
B="i2c@60027000 0x6a"
W=wake_threshold
python3 -I scripts/logrun.py --dir $D/logs --step step-08-dirty console -- python scripts/shell_send.py --boot 15 --wait 5 /dev/cu.usbmodem14201 $W $W $W $W $W "i2c write_byte $B 0x17 0x00" "i2c write_byte $B 0x58 0x81" $W $W $W $W $W "i2c write_byte $B 0x58 0x80" $W $W $W $W $W
```

Movements counted in about 25 s each: high-pass filter **0**, neighbouring samples latched **6**, the organisers'
original (unlatched, `TAP_CFG` 0x80) **16**. The original was best; both my theories were wrong, or at least their
fixes were. I took both out: `imu.c` is the official file plus the bonus and the two earlier fixes (step 7's start-up
wait, point 5's `wake_src`). The lesson, the third time in two steps: when a test disagrees with a theory, measure
the alternatives side by side before changing code. The shell's `i2c write_byte` made that a one-minute test.

**Tuning, on the original settings** (thresholds 3, 6, 12, 20, about 20 s each, same movement):

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
D=~/zephyrproject/hacktor-workshop/steps/step-08
W=wake_threshold
python3 -I scripts/logrun.py --dir $D/logs --step step-08-dirty console -- python scripts/shell_send.py --boot 15 --wait 5 /dev/cu.usbmodem14201 "$W 3" $W $W $W "$W 6" $W $W $W "$W 12" $W $W $W "$W 20" $W $W $W $W
```

Movements: 3 → 8, 6 → 14, 12 → 0, 20 → 0. Up to 6 brisk raises and shakes register; from 12 nothing does (they came
last in the run, so a tiring arm may play a part). The organisers' 6 sits at the top of the useful range: kept.

Build: no warnings, `FLASH: 465312 B`, `dram0_0_seg: 176952 B` (44.34 %).

### Step 9: Vibration

**1. Start the step** from my step 8, the first start with the new NOTE (`a67463a`):

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/step.py start 9
```

```text
created ~/zephyrproject/hacktor-workshop/steps/step-09 from your step-08
official changes step-08 -> step-09: 6 files taken as they are, 1 merged with yours
  merged with your edits: src/main.c
  you and the organisers changed the same lines; their version won there: src/power.c
  NOTE: nothing of yours is left in src/power.c: their version won on every line you changed. Fine for TODO solutions; anything else you had added there (a function, a #define your other files use) is gone. Compare with your previous step:
    diff ~/zephyrproject/hacktor-workshop/steps/step-08/src/power.c ~/zephyrproject/hacktor-workshop/steps/step-09/src/power.c
TODOs of step 9:
src/main.c:35:	/* TODO 9.5: include "haptic.h" at the top of this file and call haptic_init() here. */
src/main.c:42:	/* TODO 9.6: play HAPTIC_CLICK here, so the watch says "I have booted". */
src/haptic.c:83:	 * TODO 9.4: play the sequence. Three calls to the driver:
app.overlay:155:	/* TODO 9.1: describe the DRV2605 haptic driver chip here, as a child
prj.conf:75:# TODO 9.2: enable the haptics subsystem (CONFIG_HAPTICS) and the
CMakeLists.txt:26:    # TODO 9.3: add src/haptic.c to this list
Build: step.py build 9 -p   (first build of a step: -p)
```

The `diff` it suggests shows only my TODO 8.1 and 8.2 solutions and their comments, replaced by the organisers'
equivalent code: the harmless case, as the note says. My bonuses of steps 5-8 are in `main.c`, `imu.c`, `imu.h`,
`watchface.c` and `battery.c`. A first build, before the TODOs:

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/step.py build 9 -p -- -DCONFIG_HACKTOR_SCREENSHOT=y
```

Exit 0, no warnings (`FLASH: 465312 B`, the same as step 8: `haptic.c` isn't in the build yet).

What step 9 adds: `src/haptic.c` and `haptic.h`, for the DRV2605, the chip that drives the vibration motor and plays
any of 123 effects from its ROM, but **not in the build yet**. The driver is already in Zephyr; wiring it into the
project takes all four kinds of file, the way any chip is added to a Zephyr app:

- **9.1, `app.overlay`:** the devicetree node for the chip at I2C address 0x5A, with the motor's settings (the
  guide's table; the properties come from the driver's binding, `zephyr/dts/bindings/haptics/ti,drv2605.yaml`).
- **9.2, `prj.conf`:** `CONFIG_HAPTICS` and `CONFIG_HAPTICS_DRV2605`.
- **9.3, `CMakeLists.txt`:** `src/haptic.c` in the list of sources.
- **9.4, `haptic.c`:** play a sequence: stop, configure, start.
- **9.5 and 9.6, `main.c`:** start the haptics at boot, and a click when the watch has booted.

The JS picture for 9.1-9.3: `npm install` (Kconfig: the package is there), an entry in a config file that tells it
where the hardware is (devicetree), and adding the file to the bundle (CMake), before the first `import` (C).

**2. TODOs 9.1-9.3: wire the chip in.** The devicetree node, inside `&i2c1` in `app.overlay`, with the properties of
the binding `zephyr/dts/bindings/haptics/ti,drv2605.yaml` (only `actuator-mode` is required; the others have
defaults meant for other motors, so the guide sets them for this one):

```dts
	haptic: drv2605@5a {
		compatible = "ti,drv2605";
		reg = <0x5a>;
		zephyr,deferred-init; /* on the switched 3V3_2 rail, like the display */
		actuator-mode = "ERM"; /* a spinning eccentric mass */
		feedback-brake-factor = "4X";
		loop-gain = "MEDIUM";
		vib-rated-mv = <1384>;     /* the motor's rated voltage */
		vib-overdrive-mv = <3009>; /* the most it may be driven with */
	};
```

`prj.conf` gets `CONFIG_HAPTICS=y` and `CONFIG_HAPTICS_DRV2605=y`, and `CMakeLists.txt` gets `src/haptic.c` in
`target_sources`. The guide's checkpoint, a build before any C:

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/step.py build 9 -- -DCONFIG_HACKTOR_SCREENSHOT=y
```

Exit 0, no warnings, `FLASH: 465624 B` (+312 B): no `__device_dts_ord_... undeclared`, so the node's `compatible`,
the driver and `DEVICE_DT_GET(DT_NODELABEL(haptic))` in `haptic.c` found each other. Like a bundler that resolves an
`import` only if the package is installed and the name matches: the label `haptic` is the name, `compatible` picks
the package.

**3. TODO 9.4** (`src/haptic.c`, `haptic_play_sequence()`): stop, configure, start.

```c
	(void)haptics_stop_output(haptic);
	ret = drv2605_haptic_config(haptic, DRV2605_HAPTICS_SOURCE_ROM, &config);
	if (ret == 0) {
		ret = haptics_start_output(haptic);
	}
```

If loading the list fails, it doesn't start: the chip would replay the previous list. All of it runs under the
organisers' mutex, since the shell and the UI can both ask for a buzz: like a promise queue that makes the second
caller wait for the first.

**4. TODOs 9.5-9.6** (`src/main.c`): `#include "haptic.h"`, `(void)haptic_init();` after `display_init()` (which
switches on the rail the chip is on), and `(void)haptic_play(HAPTIC_CLICK);` once the watch face is up: "I have
booted". The `(void)`: the watch works without vibration, so a failure is only reported by `haptic_init()` itself.

**5. Build, flash, buzz:**

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/step.py build 9 -- -DCONFIG_HACKTOR_SCREENSHOT=y
python3 -I scripts/step.py flash 9 /dev/cu.usbmodem14201
D=~/zephyrproject/hacktor-workshop/steps/step-09
python3 -I scripts/logrun.py --dir $D/logs --step step-09-dirty console -- python scripts/shell_send.py --boot 6 --wait 3 /dev/cu.usbmodem14201 "device list" buzz "buzz 47" "buzz 52" "buzz 0" "buzz 124"
```

No compiler warnings (`FLASH: 465744 B`, `dram0_0_seg: 177200 B`, 44.40 %). The console:

```text
- drv2605@5a (READY)
  DT node labels: haptic
hacktor:~$ buzz
effect 14
hacktor:~$ buzz 47
effect 47
hacktor:~$ buzz 52
effect 52
hacktor:~$ buzz 0
effect must be 1..123
hacktor:~$ buzz 124
effect must be 1..123
```

The console only shows that the chip took each command, not that the motor turned: that needs a hand on the watch.
In a scripted rerun I felt two of the expected four (the start-up click, then three buzzes 5 s apart). So I typed
them myself in `miniterm`, the watch in my hand, a pause after each:

```bash
source ~/zephyrproject/env.sh && python -m serial.tools.miniterm /dev/cu.usbmodem14201 115200
```

`buzz 1`, `buzz 14`, `buzz 47`, `buzz 52`: **all four felt**. The click (effect 1) is a single tap of a few tens of
milliseconds, easy to miss when it comes at an unknown moment, as the start-up click does. Done (the guide: "`buzz`
in the console makes the watch vibrate"). (A second `miniterm` in another terminal failed with "Could not
exclusively lock port": only one program can have the port open, here the first `miniterm`, still running.)

Accessibility: vibration is a second channel, for people who can't see the display or don't look at it. The guide's
bonus, a buzz on the full hour, would use it.

**6. Bonus: a chime on every full hour, with my own pattern.** Both of the guide's ideas in one: the hourly buzz
plays a pattern composed with `haptic_play_sequence()` and `HAPTIC_PAUSE()`.

The first thought, a check in the watch face's 1 s timer, would have been silent exactly when it matters: `ui_thread`
in `display.c` calls `lv_timer_handler()` only while the display is on, so LVGL timers stop when it's dark. So the
chime has its own file and its own kernel timer:

- `src/chime.c` (new, and listed in `CMakeLists.txt`): a `k_work_delayable` scheduled for the next full hour,
  `HOUR_MS - clock_ms_of_day() % HOUR_MS` ms away, like a `setTimeout` to the next full hour that re-arms itself.
  When it fires it checks the clock again (step 10 will set the clock from the network, and a jump would make the
  schedule stale), plays the pattern only in the first 2 s of minute 0, and schedules the next one.
- The pattern: `HAPTIC_DOUBLE_CLICK`, `HAPTIC_PAUSE(300)`, `HAPTIC_BUZZ`. Different from the single start-up click,
  so the two can't be mistaken for each other.
- Quiet hours: no chime from 22:00 to 06:59 (`QUIET_FROM_HOUR`, `QUIET_UNTIL_HOUR`), so a watch worn at night doesn't
  wake anyone.
- `src/main.c`: `chime_init()` after the start-up click. A shell command: `chime` plays the pattern now, `chime next`
  says when the next check is due.

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/step.py build 9 -- -DCONFIG_HACKTOR_SCREENSHOT=y
python3 -I scripts/step.py flash 9 /dev/cu.usbmodem14201
D=~/zephyrproject/hacktor-workshop/steps/step-09
python3 -I scripts/logrun.py --dir $D/logs --step step-09-dirty console -- python scripts/shell_send.py --boot 6 --wait 3 /dev/cu.usbmodem14201 chime "chime next" "chime x"
```

No compiler warnings (`FLASH: 465916 B`, `dram0_0_seg: 177360 B`, 44.44 %). The console:

```text
hacktor:~$ chime
chime
hacktor:~$ chime next
now 16:51:48, next chime check in 491 s
hacktor:~$ chime x
usage: chime [next]
```

I felt the pattern after `chime`. Then the real test: the console closed (opening it restarts the watch, and the
clock with it, back to the build time), the watch left alone, and **at 17:00 it played the pattern by itself**.

Accessibility: the time can now be felt, not only seen, for someone who can't see the display or isn't looking at
it. Not done: telling *which* hour (a pulse per hour, like a repeater watch). A sequence holds only 8 slots, effects
and pauses together, so it would take several sequences one after the other.

### Step 10: Wi-Fi, time and notifications

**1. Start the step** from my step 9:

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/step.py start 10
```

```text
created ~/zephyrproject/hacktor-workshop/steps/step-10 from your step-09
official changes step-09 -> step-10: 6 files taken as they are, 0 merged with yours
  you and the organisers changed the same lines; their version won there: CMakeLists.txt, app.overlay, prj.conf, src/haptic.c, src/main.c, src/watchface.c
  WARNING: src/main.c is part yours, part theirs. [...]
  WARNING: src/watchface.c is part yours, part theirs. [...]
  NOTE: nothing of yours is left in CMakeLists.txt, app.overlay, prj.conf, src/haptic.c: their version won on every line you changed. [...]
note: step-10's local.conf.example has new settings: CONFIG_HACKTOR_MQTT_BROKER, CONFIG_HACKTOR_WATCH_ID, CONFIG_HACKTOR_WIFI_PSK, CONFIG_HACKTOR_WIFI_SSID.
      Copy them from ~/zephyrproject/hacktor-workshop/steps/step-10/local.conf.example into ~/zephyrproject/hacktor-workshop/local.conf, then build with -p.
TODOs of step 10:
src/main.c:37:	 * TODO 10.2: set the clock from the network.
src/main.c:53:	 * TODO 10.3: a notification arrived.
src/main.c:87:	 * TODO 10.4: tell the net module which messages you want.
src/main.c:124:	/* TODO 10.5: call network_setup() here. */
Build: step.py build 10 -p   (first build of a step: -p)
```

The biggest merge so far: the organisers changed six of the files I had touched. What each message meant:

- **NOTE, `app.overlay`, `prj.conf`, `haptic.c`:** only my TODO 9.x solutions, replaced by theirs. Harmless.
- **NOTE, `CMakeLists.txt`:** not harmless. My `src/chime.c` line (the step 9 bonus) was in the hunk where they
  added `net.c` and `notify.c`. Without it, `chime_init()` would be an undefined reference at link time.
- **WARNING, `main.c`:** `#include "chime.h"` and my `app` lines (battery test, distance, voltage) survived, but the
  `chime_init()` call and the `steps_reset` and `wake_threshold` commands (steps 7 and 8) were gone: they sat where
  the organisers put the network code.
- **WARNING, `watchface.c`:** the calls survived (`show_distance()`, the blink timer), but `show_distance()`, the
  distance label and `blink_timer_cb()` themselves didn't: the build would have stopped.

All three warnings were right; the note's wording ("fine for TODO solutions; anything else is gone") pointed at
exactly the one that mattered. I put each missing piece back, copied from `step-09`, into the merged files: the
commands after `SHELL_CMD_REGISTER(app, ...)`, `chime_init()` after the boot click, the distance label after the step
row, `show_distance()` and `blink_timer_cb()` where they were, and `src/chime.c` in `CMakeLists.txt`. Then the
first build of the step:

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/step.py build 10 -p -- -DCONFIG_HACKTOR_SCREENSHOT=y
```

Exit 0. `FLASH: 1035360 B`, more than twice step 9: Wi-Fi, the network stack and MQTT. Two warnings, both expected
until the TODOs are done: `'network_setup' defined but not used` and `'on_time' defined but not used`.

What step 10 adds:

- `prj.conf`, `app.overlay`: Wi-Fi, the network stack, MQTT, and the radio switched on.
- `local.conf.example`: four new settings, the watch id, the Wi-Fi name and password, and the broker's address.
- `src/net.c` (provided): Wi-Fi and MQTT on their own thread, the **net thread**. It puts each incoming message in a
  queue, and the UI thread calls the handler, so handlers may use LVGL freely. LVGL isn't thread-safe; the JS
  picture is a Web Worker that can't touch the DOM and `postMessage`s to the main thread instead.
- `src/notify.c` (provided): the popup.
- `src/main.c`: the TODOs.

MQTT: every device connects to one server, the **broker** (the instructor's laptop, `1883` the standard port),
publishes on topics like `hacktor/notify/all` and subscribes to the ones it wants, like a pub/sub event bus with the
broker in the middle. The messages are plain text: `hacktor/time` carries `1796817550 120` (Unix seconds and the UTC
offset in minutes).

The TODOs, all in `main.c` except the first:

- **10.1, `local.conf`:** the new settings. The broker the organisers gave: `<broker>` (an address on the room's network), port 1883 (the
  default, so only the address goes in).
- **10.2, `on_time()`:** parse the two numbers with `strtoll()` and call `clock_set()`.
- **10.3, `on_notify()`:** show the text, vibrate, keep the display on.
- **10.4 and 10.5:** subscribe to the topics in `network_setup()`, and call it from `main()`.

**2. TODO 10.1, `local.conf`.** The new settings from `local.conf.example` (the values in `local.conf`, which git
ignores):

- `CONFIG_HACKTOR_WATCH_ID="costi"`. The guide says to take it from the sticker; mine has none. `Costi` would have
  been refused: `net.c` accepts only lowercase letters and digits, at most 12, and otherwise makes an id from the MAC
  (`w` and the last three bytes in hex), which would also be unique. `share-logs` replaces the id with `<watch_id>`.
- `CONFIG_HACKTOR_WIFI_SSID="UPB-Guest"` and `CONFIG_HACKTOR_WIFI_PSK=""`: an open network, no password.
- `CONFIG_HACKTOR_MQTT_BROKER="<broker>"`: the address the organisers gave, an address on the room's network; the
  port is the default, 1883.

Then `step.py build 10 -p`: the settings are Kconfig values, read only when the build is configured.

**3. TODOs 10.2-10.5** (`src/main.c`).

10.2, `on_time()`: the payload is text, `"1796817550 120"`.

```c
	char *end;
	const long long unix_s = strtoll(payload, &end, 10);

	if (end == payload) {
		return;
	}

	const char *rest = end;
	const long offset_min = strtol(rest, &end, 10);

	if (end == rest) {
		return;
	}
	clock_set(unix_s, (int)offset_min);
```

`strtoll()` stops at the space and says where (`end`); `strtol()` goes on from there. JS would write
`const [s, off] = payload.split(" ").map(Number)` and check for `NaN`; here an unchanged `end` means "no number".
A payload that isn't two numbers leaves the clock alone instead of setting it to 1970.

10.3, `on_notify()`:

```c
	notify_show(payload);
	(void)haptic_play(HAPTIC_ALERT_750MS);
	power_stay_awake(NOTIFY_SHOW_MS + 1000);
```

The long alert, not a click: a message should feel different from the boot click and the hourly chime (step 9).
`power_stay_awake()` because the watch may have been dark when the message came.

10.4 and 10.5: `net_subscribe()` for `hacktor/time` (`on_time`), `hacktor/notify/all` and `notify_topic`, which is
`hacktor/notify/<id>` (both `on_notify`); then `network_setup()` in `main()` after `display_start()`. Like
`bus.on(topic, handler)` before `bus.connect()`.

**4. Build, flash, console:**

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/step.py build 10 -- -DCONFIG_HACKTOR_SCREENSHOT=y
python3 -I scripts/step.py flash 10 /dev/cu.usbmodem14201
D=~/zephyrproject/hacktor-workshop/steps/step-10
python3 -I scripts/logrun.py --dir $D/logs --step step-10-dirty console -- python scripts/shell_send.py --boot 25 --wait 3 /dev/cu.usbmodem14201 app "wifi status"
```

No compiler warnings now. `FLASH: 1035984 B`, and `dram0_0_seg: 345304 B`, **86.52 %** of the RAM: the Wi-Fi stack's
buffers, almost double step 9. Worth remembering if step 11 runs short of memory. The console:

```text
Hacktor Watch, step 10. Owner: <owner>, id: <watch_id>
<inf> net: joining Wi-Fi 'UPB-Guest'
<inf> net: Wi-Fi up, address <ip>
<inf> net: connecting to MQTT broker <ip>:1883 as '<watch_id>'
<inf> net: MQTT connected
owner:   <owner> (id <watch_id>, step 10)
clock:   2026-12-12 17:19:24 (from the network)
mqtt:    connected
```

Wi-Fi up 3 s after boot that time, 10 s another time. The bootloader's `SHA-256 comparison failed` … `Attempting to
boot anyway...` isn't new: it's in every console log since step 1, a field of the image header that Zephyr's build
doesn't fill.

**5. Check it.** In the room:

- **The projector** listed my id: the watch publishes `hacktor/status/<id>` every 10 s.
- **The face** (`steps/step-10/screenshots/step10_face.png` in the steps repo): the Wi-Fi icon lit, left of the
  centre.
- **The popup without the network:** `notify Hello there` in the console (`step10_notify.png`): a bell, the text in
  white on dark blue, and the long alert.
- **A message through the broker:** I didn't know whether the instructor had sent one, so I sent one to my own watch
  only, on `hacktor/notify/<id>` (not `all`: that would buzz every watch in the room). The guide's
  `tools/notify.py` needs `paho-mqtt`; instead, a few lines of Python write the MQTT bytes, CONNECT and PUBLISH, a few
  bytes each, and `nc` sends them, under its own client id (the same id as the watch would make the broker
  disconnect the watch):

  ```text
  cd ~/zephyrproject/hacktor-workshop/steps/step-10
  python3 -I tools/mqtt_bytes.py hacktor/notify/<id> "Hello from my laptop" <id>-laptop | nc -w 2 <broker> 1883
  ```

  Why `nc` and not Python's own socket: Python got `No route to host`, although `nc` reached the broker. Most likely
  macOS's Local Network privacy setting, which blocks programs that weren't granted access to the local network;
  the system's `nc` is allowed. The broker answered `20 02 00 00`, a CONNACK with code 0, "accepted".

  The first try, with a screenshot, showed no popup: the screenshot tool restarts the watch, Wi-Fi took about 10 s
  that time, and a QoS 0 message sent while the watch is offline is simply gone. A subscriber on `hacktor/#` from the
  laptop then showed the message passing through the broker, and **sent to the running watch, it showed the popup
  and buzzed.**

Done: Wi-Fi and MQTT up, the id on the projector, the time from the network, a message shown with a buzz. Every watch
buzzing for the instructor's message I can't confirm: I don't know whether one was sent; `hacktor/notify/all` goes
through the same `on_notify()`.

**6. Bonus: a message from the laptop, and a read receipt when the popup is tapped.** Both of the guide's ideas.
The first is point 5's test: a message from my laptop through the broker, to my own watch rather than a
neighbour's (that needs their id and their OK). The script is in the steps repo, `steps/step-10/tools/mqtt_bytes.py`,
standard library only, sent with `nc`.

The second: the watch answers when the popup is tapped.

- `src/notify.c`/`notify.h`: `notify_set_tap_handler(fn)`. The popup already closed on `LV_EVENT_CLICKED`; now it
  first calls `fn` with the text it showed (`lv_label_get_text()`). A callback, like
  `popup.addEventListener("click", ...)`, so `notify.c` doesn't need to know about MQTT.
- `src/main.c`: `on_popup_tap()` publishes `seen: <text>` on `hacktor/reply/<id>`, a topic of its own, so it can't
  confuse the instructor's tools. QoS 1: the broker confirms it got it (`net.c` sends it once, without resending).
  A read receipt.

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/step.py build 10 -- -DCONFIG_HACKTOR_SCREENSHOT=y
python3 -I scripts/step.py flash 10 /dev/cu.usbmodem14201
```

No compiler warnings (`FLASH: 1036016 B`, `dram0_0_seg: 345368 B`, 86.53 %). The test: a subscriber on the laptop
for `hacktor/reply/<id>` (the same byte-building idea, `CONNECT` and `SUBSCRIBE`, piped into `nc`), and on the watch
`notify Tap me please` from the console, 25 s after the restart so that Wi-Fi and MQTT were up. I tapped the popup:

```text
<inf> net: MQTT connected
hacktor:~$ notify Tap me please
```

The laptop received `hacktor/reply/<id>` with `seen: Tap me please`. A popup the console showed, but the receipt
went through the broker like any message.

Accessibility: the receipt tells the sender the message was read, without a second channel. Not changed, but noted:
the popup shows texts over 24 characters in 14 px, small by the step 2 check.

### Step 11: a quiz on the wrist

**1. Start the step** from my step 10:

```bash
source ~/zephyrproject/env.sh
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/step.py start 11
```

```text
created ~/zephyrproject/hacktor-workshop/steps/step-11 from your step-10
official changes step-10 -> step-11: 3 files taken as they are, 1 merged with yours
  merged with your edits: CMakeLists.txt
  you and the organisers changed the same lines; their version won there: src/main.c
  WARNING: src/main.c is part yours, part theirs. [...]
TODOs of step 11:
src/quiz.c:132:	 * TODO 11.2: which quadrant did the finger land on?
src/quiz.c:209:	 * TODO 11.1: a question arrived.
Build: step.py build 11 -p   (first build of a step: -p)
```

The smallest merge in a while: the organisers' step 11 adds `src/quiz.c` and `src/quiz.h`, one line in
`CMakeLists.txt` (merged next to my `src/chime.c`), `quiz_init()` in `main()`, and their own answers to TODOs
10.2-10.5 in `src/main.c`. Those are where their version won, and they took two things of mine with them:

- **The read receipt** (step 10 bonus): the `on_popup_tap()` function went, because it sat right before the
  `status_work_fn()` comment they didn't change but next to code they did; the line registering it,
  `notify_set_tap_handler(on_popup_tap)`, went with their `network_setup();`. What stayed of mine, `reply_topic` and
  its `snprintk()`, would have built without a warning and done nothing: an unused topic name. Only `diff` against
  my step 10 showed it.
- **The long alert** for a notification: their `on_notify()` vibrates with `HAPTIC_DOUBLE_CLICK`. That is the
  quiz's "right answer" buzz now, so a message and a right answer would feel the same; I put
  `HAPTIC_ALERT_750MS` back. (The quiz's wrong answer is the long alert too, but a message also brings a popup;
  wrong answers come only during a quiz.)

Their `on_time()` replaced mine; it also refuses a time of 0 or less and prints a message, so I kept theirs.
`notify.c`/`notify.h` (the tap hook), `watchface.c`, the `steps_reset`/`wake_threshold` commands and
`chime_init()` were untouched by them and came through.

```bash
python3 -I scripts/step.py build 11 -p -- -DCONFIG_HACKTOR_SCREENSHOT=y
```

No compiler warnings. `FLASH: 1082412 B` (12.90 %, 46 KB more than step 10: the quiz screen and a 32 px font),
`dram0_0_seg: 345528 B` (86.58 %).

**2. TODOs 11.1 and 11.2** (`src/quiz.c`).

11.1, `on_question()`: the payload is `"7 4 20000"`, question id, number of options, time limit in ms.

```c
	if (sscanf(payload, "%d %d %d", &qid, &options, &limit_ms) != 3) {
		printk("quiz: bad question '%s'\n", payload);
		return;
	}
	if (options < 2 || options > MAX_OPTIONS || limit_ms < 1000 || limit_ms > 120000) {
		printk("quiz: question out of range: %d options, %d ms\n", options, limit_ms);
		return;
	}
	show_question(qid, options, limit_ms);
```

`sscanf()` returns how many numbers it read, like a regex that must fill all three groups. Anything else from the
network is refused, not guessed at: an `options` of 9 would index past the four quadrants.

11.2, `panel_pressed_cb()`: which quadrant the finger landed on.

```c
	lv_indev_get_point(lv_indev_active(), &point);
	choice = (point.x >= SCREEN_CENTER ? 1 : 0) + (point.y >= SCREEN_CENTER ? 2 : 0);
	if (choice >= option_count) {
		return;
	}

	const int64_t reaction_ms = k_uptime_get() - question_shown_ms;

	snprintk(payload, sizeof(payload), "%d %d %lld", question_id, choice,
		 (long long)reaction_ms);
	(void)net_publish(answer_topic, payload, NET_QOS_1);
	printk("quiz: answered %c in %lld ms\n", 'A' + choice, (long long)reaction_ms);
```

The right half adds 1, the bottom half adds 2: A 0, B 1, C 2, D 3. In the DOM, `event.clientX`/`clientY` against
the middle of the element. A tap on a quadrant that isn't offered (the black bottom half of a 2-option question) is
ignored. The `printk()` is mine, so the console shows the answer without a broker. The panel listens for
`LV_EVENT_PRESSED`, not `CLICKED`: the reaction time is taken when the finger lands, like `pointerdown` rather than
`click`.

**3. Build, flash, screenshots:**

```bash
python3 -I scripts/step.py build 11 -- -DCONFIG_HACKTOR_SCREENSHOT=y
python3 -I scripts/step.py flash 11 /dev/cu.usbmodem14201
D=~/zephyrproject/hacktor-workshop/steps/step-11
python3 -I scripts/logrun.py --dir $D/logs --step step-11-dirty console -- python $D/tools/screenshot.py /dev/cu.usbmodem14201 @sleep 3 "quiz 4 20" @sleep 4 @shot $D/screenshots/step11_quiz4.png "quiz 2 20" @sleep 4 @shot $D/screenshots/step11_quiz2.png
```

No compiler warnings, `FLASH: 1082524 B`. The shell's `quiz [options] [seconds]` shows a test question without the
broker (question id 0). `step11_quiz4.png`: four quadrants, red A, blue B, amber C, green D, each with its letter in
white, and the white countdown ring around the edge. `step11_quiz2.png`: A and B, the bottom half black.

Accessibility: the letters mean colour is never the only cue (the projector shows the same letters), and the
answer is confirmed by a click and by the other quadrants fading, not by colour alone. Not changed: the white
letter on amber C is the weakest pair by contrast.

**4. A tap, from the watch to the broker.** A subscriber on the laptop for `hacktor/quiz/answer/<id>` (CONNECT and
SUBSCRIBE bytes into `nc`, as in step 10), and `quiz 4 20` then `quiz 2 20` on the watch:

```text
quiz: answered D in 3355 ms
quiz: answered B in 3729 ms
```

The laptop received only `0 3 3355`. Not the watch's fault: my subscriber's CONNECT promised a keep-alive of 30 s
and then sent nothing, so the broker closed it after 1.5 times that, 45 s; the B answer came at about 56 s. With
keep-alive 0 (none), a second run, `quiz 2 30`, a tap on the black half first and then on B:

```text
quiz: answered B in 4628 ms
```

and the laptop received `0 1 4628`: question 0, choice B, 4.6 s. One answer logged, so the black half was ignored.

The test answers, question 0, also reached the instructor's laptop; its quiz most likely ignores them, as no
question 0 was running. 11.1 is tested only by the real quiz: a question on `hacktor/quiz/question` from my laptop
would have gone to every watch in the room.
