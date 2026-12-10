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
~/zephyr-toolchains/
  xtensa-espressif_esp32s3_zephyr-elf/   ← the cross-compiler (§5: SDK 0.17.4 GCC, Intel-Mac workaround)
  esp-emu-1.5.0-x86_64-unknown-linux-gnu/ ← the ESP32-S3 emulator, Linux build (§12)
Podman VM "podman-machine-default" ← a small Linux VM that runs the emulator's container (§13)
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

cat zephyr/VERSION      # → 4.4.2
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

## 13. The Podman VM (runs the emulator's container)

**Why there's a VM:** containers need a Linux kernel, and macOS doesn't have one. So Podman runs a small Linux
virtual machine, the "Podman machine". Every `podman run` happens inside it. Docker Desktop works the same way.
The emulator (§12) is a Linux program, so it runs in a container in this VM.

State on 2026-12-10 (it was created before this setup, about 9 months ago):

| | |
|---|---|
| Name | `podman-machine-default` (the default, so commands don't need the name) |
| Type | `applehv`, Apple's built-in Hypervisor framework |
| Resources | 6 CPUs, 2 GiB RAM, 100 GiB disk. Enough for the emulator |
| Podman version | 5.7.1 |
| Starts automatically? | **No.** After every reboot, run `podman machine start` before using the emulator |
| Shared folders | Your home folder and `/private` are visible inside it, so `emu.py` can mount `~/zephyr-toolchains/…` and your build folder |
| Container image | `docker.io/library/debian:stable-slim` (81 MB), downloaded on first use. Any Linux image would do, since esp-emu is a static binary |

```bash
podman machine list            # is it running? → "Currently running"
podman machine start           # start it (after a reboot)
podman machine stop            # stop it when you're done (frees the 2 GiB RAM it reserves)

podman ps                      # containers running right now. hacktor-emu = the emulator
podman stop hacktor-emu        # stop the emulator if it keeps running

podman images                  # downloaded images (debian:stable-slim)
podman pull docker.io/library/debian:stable-slim   # refresh that image (optional)
```

`emu.py` checks the VM state first. If the VM is stopped, it prints `the Podman VM is not running … Start it with:
podman machine start` instead of a raw Podman error.

**Not set up (fallback only):** if the Intel-Mac compiler ever fails on Saturday, this VM could also run a Linux
build container with the official Zephyr SDK 1.0.1. You'd build there and flash from the Mac with `west flash`.
That isn't configured, because the current compiler builds the whole workshop firmware.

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

## 15. First time you plug in the watch: what is it, and what is it doing? (written 2026-12-10, not yet tried on a watch)

Three layers, from "works with any firmware" to "needs the workshop firmware". Do them in this order on Saturday,
**before** the first `west flash`. Every command assumes `source ~/zephyrproject/env.sh` and a USB-C *data* cable.

### a) Find the port (macOS side)

```bash
ls /dev/cu.usbmodem*        # e.g. /dev/cu.usbmodem1101. Nothing? Try another cable: charge-only cables show nothing.
# The ESP32-S3 talks USB by itself (no USB-serial chip). macOS lists it as "USB JTAG/serial debug unit",
# vendor ID 0x303a (Espressif):
system_profiler SPUSBDataType | grep -A6 -i "jtag"
```

### b) Ask the chip (esptool, works whatever firmware is on it)

esptool talks to the ROM bootloader built into the chip, so it doesn't matter what firmware is installed.
It resets the watch into download mode, so the running firmware stops until the next reset.

```bash
PORT=/dev/cu.usbmodem1101
esptool --port $PORT chip-id             # chip model + revision, features (Wi-Fi, BLE, PSRAM size), crystal, MAC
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
| `kernel heap`, `kernel uptime`, `kernel version` | Heap usage, time since boot, Zephyr version |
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
du -sh zephyr modules   # → 1.5G zephyr, 5.0G modules (most of the ~7 GB)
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
git clone https://github.com/hacktorwatch/hacktor-workshop                 # §10
west build -p -b esp32s3_devkitc/esp32s3/procpu -d build-hacktor hacktor-workshop
```

The article also mentions NXP's MCUXpresso Installer (a GUI that sets all this up). It's NXP-specific; not relevant here.
