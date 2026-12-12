# Gotchas, by situation

Known traps on this setup that SKILL.md doesn't already state, each learned the hard way or checked by `scripts/check_docs.py`. **Don't read this whole
file:** before working in one of these situations, load just its section, and load it again when you switch:

```bash
cd ~/Desktop/github/smartwatch-with-zephyr/.claude/skills/hacktor-watch-mentor
python3 -I scripts/section.py references/gotchas.md flashing    # or: building, shell, emulator, ...
```

Each line ends with where the full story is (`§N` = `references/setup-log.md` section N; read it with
`python3 -I scripts/section.py references/setup-log.md N`).

## Building

- Add `-p` (pristine, build from scratch) the first time after creating `local.conf` and every time you move to another step with git; otherwise leave it out, a normal build takes seconds (hacktor.md → "How the steps work").
- `dram0` (internal data RAM) is at 83% in the `solution` build, and one full 240×240 frame is about 115 KB. A big static buffer fails at link time with "region `dram0_0_seg' overflowed" (§10, hardware.md).
- Don't read a whole build log: `west build … 2>&1 | grep -E "error|warning|FLASH|dram0" | head -20`. On a failure, the first `error:` is the real one: `… 2>&1 | grep -m1 -B5 -A15 "error:"`.
- Stay on Zephyr v4.4.0 until after the workshop, even though 4.5 is out (§10, §16).

## Step folders (step.py)

- The code of step N is in `~/zephyrproject/hacktor-workshop/steps/step-NN/`, built into `~/zephyrproject/build-step-NN`. Edit there, not in `hacktor-workshop/src/` (that's the organisers' `main`, the full solution) (§23).
- `start N` reports files where the learner's lines lost to the official ones: if their TODO solution "disappeared", it's in `step-(N-1)`, by design (§23).
- `steps/` is the learner's own repository: commit there (`cd …/steps`), not in `hacktor-workshop` (§23).
- `local.conf` must only set what the current step's `Kconfig` declares: an unknown `CONFIG_HACKTOR_…` stops the build ("Aborting due to Kconfig warnings"). Steps 1–9: only the owner name; step 10 adds watch id, Wi-Fi, broker. Copy from the step's own `local.conf.example`, not from `main`'s. `step.py start` warns (§24 step 1, point 8).
- Raw logs in `step-NN/logs/` are git-ignored on purpose (watch id, Wi-Fi name, IPs). To publish them: `step.py share-logs N`, then read `logs-shared/` before committing (§23).
- `start N` prints CONFLICT for a file the learner renamed or removed that the organisers changed: their changes must be applied by hand, using the `git diff` it prints (§23).
- Never `--replace` a step folder without saying so: the old one goes to `steps/.trash/`, but the learner may not know (§23).

## Flashing and the console

- `west flash -d DIR -H` (or any `west flash` on a build that looks stale) **rebuilds DIR first**. Add `--no-rebuild` when you only want to flash, and always for option 2's `build-hacktor-sdk101` (§17, §18).
- The factory firmware is backed up and verified (`backup/factory-firmware.bin`, 2026-12-12, §15 g), so flashing this watch is safe; `erase-flash` stays forbidden anyway (`.claude/settings.json`). Before the very first flash of another watch, back up its original firmware once: `esptool --port PORT read-flash 0 ALL backup/factory-firmware.bin` (§15 b).
- No `/dev/cu.usbmodem*` at all = a charge-only cable. Flashing fails or the port never appears = hold BOOT, press and release RESET, release BOOT, flash again (hardware.md → USB).
- Each reset makes the port disappear and come back: an open console loses the connection, so reopen it (hardware.md → USB).
- Open the console with `--dtr 0 --rts 0`, or connecting restarts the watch (§15 c).
- At boot, `SHA-256 comparison failed … Attempting to boot anyway` is harmless: Zephyr's simple-boot image has no appended checksum. And opening the port with pyserial restarted the watch (`rst:0x15 USB_UART_CHIP_RESET`) even with DTR and RTS off (§24, step 1).
- To keep what the console, a build or a flash printed, run it through `scripts/logrun.py LABEL -- COMMAND`: it saves to `~/zephyrproject/logs/` and `latest_LABEL.log` points to the newest. Read a saved log from its first error, not whole (§22).
- `local.conf` (watch id, Wi-Fi, MQTT broker) doesn't exist until Saturday. Without it the firmware builds in offline mode with the radio off (§10).

## The Zephyr shell

- Device names are devicetree node names: `i2c scan i2c@60027000`, not `i2c1`. Tab completes them (§15 d).
- A reply that starts with the parent's "Subcommands:" list means the command **doesn't exist** in this firmware. `kernel heap` needs `CONFIG_SYS_HEAP_RUNTIME_STATS=y`; `kernel reboot` needs `CONFIG_REBOOT=y` (§15 d, §18).
- A driver's commands and devices appear only from the workshop step that enables it (§15 d).
- Before giving the learner a shell command, check it's real: `python3 -I scripts/check_docs.py --levels 4` runs every shell command the docs mention against the firmware (§18).

## Emulator

- `emu.py --log` also saves the output (§22).
- `scripts/emu.py` runs a build in esp-emu inside the Podman VM, which **doesn't start on its own**: `podman machine start`, and `podman machine stop` when done (§12, §13).
- **Use it for:** boot problems, shell commands (TODO 1.1 `hello`), console output, I2C register logic against a fake chip (`--fake-imu STEPS` = fake LSM6DSL with `WHO_AM_I 0x6A`), Wi-Fi and MQTT logic (§12).
- **It can't show** the screen, touch, haptics or battery: no emulated GC9A01, CST816, DRV2605 or MAX17048, and their init logs `-14`. For steps 2–6, 8, 9 and 11 it only proves the code builds and boots (§12).
- With a fake DRV2605 the driver's init times out (`-116`), so `buzz` answers `-19`: an emulator limit, not a bug (§18).
- Scripted run, no terminal needed: `python3 -I scripts/emu.py --build <dir> [--fake-imu N] --seconds 75 -- --inject-on '<late boot line>' --inject '<command>\r'`. Exit code 255 only means `--seconds` stopped it. Afterwards `podman ps` should show no `hacktor-emu` (§12).
- `LSM6DSL ready (WHO_AM_I 0xff)` from the solution firmware is a labelling bug in `imu.c` (it prints `WAKE_UP_SRC`); the real check passes (§12).

## Option 2 container (SDK 1.0.1)

- Use it only when the native GCC 12 looks guilty: a compiler error others don't get, or behaviour that differs from the organisers' builds. Building both ways and comparing rules the compiler in or out (§17).
- `python3 -I scripts/container_build.py --pristine` builds into `~/zephyrproject/build-hacktor-sdk101`. Extra west options go after `--` (§17).
- Flash it from the Mac with `--no-rebuild`: the Mac can't re-run that build's CMake (§17).
- The VM's disk file only grows: `podman machine ssh sudo fstrim -av` gives deleted space back (§13).

## Crashes

- The CPU is Xtensa LX7, not Arm: a crash prints `** FATAL EXCEPTION`, `EXCCAUSE n (reason)` and `PC 0x…`, not a HardFault (§15 f, arm-vs-xtensa.md).
- Decode `PC` with the `zephyr.elf` **of the build that was flashed**: `${CROSS_COMPILE}addr2line -e <build>/zephyr/zephyr.elf -f -p -i 0x…` (§15 f).
- `a0` is a windowed return address: replace its top 2 bits with those of `PC` before decoding (arm-vs-xtensa.md).

## Books in backup/

- Search first, read one page: `books.py search` → `books.py show SLUG <PDF page>`. Never open a whole book (§19).
- Which book: `zephyr-cookbook` for Zephyr itself (Kconfig, devicetree, drivers, threads); `bare-metal-c` for what Zephyr hides (registers, linker, peripherals; STM32, so explain ideas, not register names); `arm-debugging` for debugging technique and crash analysis (Cortex-M: translate HardFault to Zephyr's fatal error); `armv8-reversing` only for the ELF format (ch. 2) and readelf/objdump (ch. 9) (§19).
- They're copyrighted: summarise, cite `p.N (PDF M)`, quote at most a sentence. Never paste their text into the repo or send it to an outside service (§19).

