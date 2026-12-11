# Arm Cortex-M vs Xtensa LX7: a cheat sheet for the Hacktor Watch

The Hacktor Watch 2.0 runs Zephyr on an **ESP32-S3**, which has two 32-bit **Xtensa LX7** cores. Most embedded books,
courses and forum answers use **Arm Cortex-M** chips instead (STM32, nRF52, RP2040). This page says what carries over
from those and what doesn't. The Arm side is an STM32F4-class **Cortex-M4**, the chip used by the Arm books in
`backup/` (`bare-metal-c`, `arm-debugging`, see [setup-log §19](setup-log.md)). The Raspberry Pi in
`armv8-reversing` is a different Arm family (64-bit Cortex-A running Linux) and isn't compared here.

Facts about the watch's chip come from its core configuration in the Espressif HAL
(`modules/hal/espressif/components/xtensa/esp32s3/include/xtensa/config/core-isa.h`, core `LX7_ESP32_S3_MP`) and from
the workshop build (`~/zephyrproject/build-hacktor`, checked 2026-12-11). [1–5]

## In one minute

- **Your C code doesn't care.** Zephyr hides the CPU: `k_msleep()`, `i2c_write_dt()`, LVGL and devicetree work the same
  on both. Think of it like JavaScript running on V8 or SpiderMonkey: the engine differs, your code doesn't.
- **You meet the CPU when something goes wrong:** a crash dump, a register view in a debugger, a disassembly. There
  the names, the registers and the way functions call each other are different.
- **The biggest difference is register windows.** On Arm, a function saves registers on the stack (`push`) and the
  return address lives in `lr`. On the watch, every call slides a "window" over 64 hardware registers, and the return
  address arrives in `a0`. That's why a crash dump shows `a0`…`a15` and why Arm stack-trace habits don't transfer.
- **Different company model.** Arm sells one fixed instruction set to many chip makers. Cadence sells Xtensa as a
  *configurable* core: each chip maker picks options, so an ESP32-S3 Xtensa isn't identical to an ESP8266 Xtensa.
  Espressif's newer chips (ESP32-C3, C6, H2, P4) use RISC-V instead. [3, 7]

## At a glance

| | Arm Cortex-M4 (e.g. STM32F4) | Xtensa LX7 in the ESP32-S3 (the watch) |
|---|---|---|
| Who designs the core | Arm, one instruction set per profile (Armv7E-M) | Cadence (Tensilica); every licensee configures it. ESP32 = LX6, ESP32-S2/S3 = LX7, ESP8266 = LX106 |
| Cores on the chip | Usually 1 | 2 (PRO_CPU and APP_CPU). The workshop uses only the first: target `…/procpu`, `CONFIG_MP_MAX_NUM_CPUS=1`, `# CONFIG_SMP is not set` |
| Clock | Up to 168–180 MHz (STM32F4) | 240 MHz (`CONFIG_XTENSA_CCOUNT_HZ=240000000`) |
| Byte order | Little-endian | Little-endian (`XCHAL_HAVE_BE 0`; `readelf`: "little endian", "Tensilica Xtensa Processor") |
| Instruction sizes | Thumb-2: 16 and 32 bits | 24 bits, plus 16-bit "density" forms (`.n` suffix, e.g. `ret.n`). In the workshop firmware: 37% of instructions are 16-bit |
| Registers you see | `r0`–`r12`, `sp` (`r13`), `lr` (`r14`), `pc` (`r15`), `xPSR` | `a0`–`a15`, a window onto **64 physical registers** (`XCHAL_NUM_AREGS 64`), plus `pc`, `ps`, `sar` and loop registers |
| Function calls | `bl` / `bx lr`; registers saved with `push`/`pop` | Register windows: `call8` / `entry` / `retw.n`. No `push`/`pop` instructions |
| Floating point | Single precision (Cortex-M4**F**) | Single precision (`XCHAL_HAVE_FP 1`, no double). Off in the workshop build: `# CONFIG_FPU is not set` |
| Multiply / divide | Yes / yes | Yes / yes (`MUL32`, `DIV32`), plus a 16-bit MAC unit and zero-overhead loops |
| Extras | DSP instructions (SIMD on 8/16-bit values) | 128-bit vector instructions for AI and DSP (used by Espressif's libraries, not by the workshop) |
| Interrupts | NVIC in the core (up to 240 lines, priorities) | 32 core interrupts (`XCHAL_NUM_INTERRUPTS 32`); Espressif's **interrupt matrix** routes the chip's ~100 sources onto them |
| Memory protection | MPU, 8 regions (optional, present on STM32F4) | No MPU in the core (`XCHAL_HAVE_MPU 0`); Espressif adds its own permission-control hardware outside it |
| Hardware breakpoints / watchpoints | 6 / 4 (FPB and DWT) | **2 / 2** (`XCHAL_NUM_IBREAK 2`, `XCHAL_NUM_DBREAK 2`) |
| Debug connection | SWD with a probe (ST-Link, J-Link) | JTAG built into the chip's USB port: the same USB-C cable carries console and debugger, no probe needed |
| Boot | Vector table at a fixed address: initial `sp`, then reset handler | ROM bootloader picks the boot mode (that's how esptool talks to it, setup-log §15 b), then loads the app from flash |
| GCC | Upstream GCC (`arm-zephyr-eabi-*`, `arm-none-eabi-*`) | GCC built for this exact core configuration (`xtensa-espressif_esp32s3_zephyr-elf-*`, from the Zephyr SDK) |
| Rust | Official targets (`thumbv7em-none-eabihf`) | Needs Espressif's toolchain, installed with `espup` |

## Register windows, explained

On Arm, each function shares the same 16 registers. Before using some, a function saves the old values on the stack
(`push {r4, lr}`) and restores them before returning (`pop {r4, pc}`).

The watch's LX7 has 64 physical registers but shows only 16 at a time, named `a0`–`a15`. A call **slides the window**
forward, so the called function gets fresh registers without touching memory:

```text
physical registers:  … | caller's a0–a7 | caller's a8–a15 | …
                                         └ callee's a0–a7 ┘ └ callee's a8–a15 ┘    (after call8 + entry)

caller puts arguments in a10, a11, …  →  callee reads them as a2, a3, …
callee leaves its result in a2       →  caller reads it as a10
```

- `call8` slides by 8 (`call4` and `call12` exist too), and puts the return address in the callee's `a0`.
- `entry a1, N` at the start of each windowed function finishes the slide and reserves `N` bytes of stack (`a1` =
  stack pointer). `N` depends on the function: the workshop's `main` uses `entry a1, 32`.
- `retw.n` slides back and returns.
- When all 64 registers are in use (deep call chains), the CPU raises a **window overflow** exception and Zephyr saves
  the oldest window to the stack. Returning far enough back raises a **window underflow** and reloads it. You don't
  write this code; it explains why a crash dump's registers may come partly from the stack.

The workshop's `main` (from `objdump`; `l32r` loads a 32-bit constant, `callx8` calls through a register):

```text
42008b44 <main>:
  entry   a1, 32               ; new window, 32-byte stack frame
  call8   net_watch_id         ; result comes back in a10
  or      a13, a10, a10        ; copy it to a13 (the 4th argument of the next call)
  l32r    a12, …               ; 3rd argument: a string
  l32r    a10, …               ; 1st argument: the format string
  movi    a11, 11              ; 2nd argument: 11
  l32r    a8, printk
  callx8  a8                   ; printk(fmt, 11, str, id)
  call8   display_init
  bgez    a10, main+0x2c       ; branch if display_init() returned >= 0
```

Across the whole firmware there are 5,143 `entry` instructions and 5,141 `retw` returns, against 3 `call0` (the
non-windowed calling style, used by a few low-level routines and by the ESP8266). [2, 3, 6]

## The same idea in both instruction sets

| Task | Arm Cortex-M (Thumb-2) | Xtensa LX7 (windowed) |
|---|---|---|
| Load / store a word | `ldr r0, [r1, #4]` / `str r0, [r1, #4]` | `l32i a2, a3, 4` / `s32i a2, a3, 4` |
| Load a 32-bit constant | `ldr r0, =value` or `movw`/`movt` | `l32r a2, label` (from a nearby literal pool) or `movi` for small values |
| Add | `add r0, r1, r2` | `add a2, a3, a4` |
| Compare and branch | `cmp r0, #0` then `beq label` | `beqz a2, label` (compare is part of the branch) |
| Call a function | `bl func` | `call8 func` (or `callx8 a8` through a register) |
| Start of a function | `push {r4-r7, lr}` | `entry a1, N` (`N` = stack frame size, 32 in `main`) |
| Return | `pop {r4-r7, pc}` or `bx lr` | `retw.n` |
| Arguments → result | `r0`–`r3` → `r0` | callee's `a2`–`a7` → callee's `a2` |

The Nullcon talk compiles the same Hello World for both: about 9 instructions on Arm and about 6 on windowed Xtensa,
because Xtensa skips the save and restore of registers. [6]

## Crashes and debugging

| | Arm Cortex-M | The watch (Xtensa LX7 + Zephyr) |
|---|---|---|
| A bad pointer or illegal instruction | HardFault (or MemManage / BusFault / UsageFault) | An exception; Zephyr prints `** FATAL EXCEPTION` |
| Why it crashed | Fault status registers: CFSR, HFSR, MMFAR, BFAR | `EXCCAUSE n (reason)`, e.g. `29 (store prohibited)`, `28 (load prohibited)` |
| Where | The `pc` saved on the stack by the fault | `PC 0x…` in the dump |
| Which memory address | MMFAR / BFAR | `VADDR` (`0` = NULL pointer) |
| Turn the address into a line | `arm-…-addr2line -e zephyr.elf 0x…` | `${CROSS_COMPILE}addr2line -e zephyr.elf -f -p -i 0x…` (setup-log §15 f) |
| Caller | `lr` | `a0`, but as a *windowed* return address: its top 2 bits hold the window size (`call8` → `0x8…`). To decode it, replace those bits with the top bits of `PC` (`0x80376304` → `0x40376304`) |
| Debugger connection | SWD probe | Built-in USB JTAG, with Espressif's OpenOCD (not set up in this repo) |
| Hardware breakpoints / watchpoints | 6 / 4 | 2 / 2 |

A full worked crash (built, crashed in the emulator, decoded) is in [setup-log §15 f](setup-log.md). [1, 4]

## Security notes (from the Nullcon talk)

Carel van Rooyen and Philipp Promeuschel compared exploiting the two at Nullcon Goa 2018. Their main points: [6]

- **No `push`/`pop` on windowed Xtensa makes classic return-oriented programming (ROP) harder.** On Arm, the attacker
  chains small pieces of code ending in `pop {…, pc}`. With register windows, saved registers come back through the
  window-underflow handler instead, so the talk turns to jump-oriented programming (JOP).
- **On the ESP8266, the talk finds ROP gadgets easily:** its LX106 uses the non-windowed `call0` style, so
  return-based gadgets like Arm's exist. This is about that one technique, not a general security ranking of the chips.
- **A stack buffer overflow on Xtensa still works:** it overwrites saved `a0`–`a7`, and the window-underflow handler
  restores the attacker's values on return, including the return address.
- Instruction and data memory sit in separate address ranges on both, which the talk counts as built-in "no execute"
  protection (the talk's view; the ESP32-S3 can map some RAM for code too). Zephyr's stack canaries
  (`CONFIG_STACK_CANARIES`) aren't enabled in the workshop build.

## Look at the watch's build yourself

```bash
source ~/zephyrproject/env.sh
build=~/zephyrproject/build-hacktor
elf="$build/zephyr/zephyr.elf"

"${CROSS_COMPILE}readelf" -h "$elf"                         # → Machine: Tensilica Xtensa Processor, little endian
"${CROSS_COMPILE}objdump" -d --disassemble=main "$elf"      # main's instructions: entry, call8, l32r, callx8
grep -E "CONFIG_(XTENSA|SMP|FPU|MP_MAX_NUM_CPUS)(=| is not set)" "$build/zephyr/.config"
```

| File in the build folder | What to look up |
|---|---|
| `zephyr/zephyr.elf` | Symbols, instructions, source lines. Keep the one from the build you flashed |
| `zephyr/zephyr.map` | Where the linker put code and data, and what fills RAM (`dram0` is at 83%) |
| `zephyr/zephyr.dts` | The final wiring: board devicetree plus the watch's `app.overlay` |
| `zephyr/.config` | Every Kconfig setting: architecture, console, drivers, SMP, FPU |

For an Arm build, the same commands work with that build's tools (`arm-zephyr-eabi-*` from the Zephyr SDK).

## Moving code between an Arm board and the watch

- **Application code carries over:** Zephyr APIs, LVGL screens, MQTT handling, as long as the other board has the
  same kind of devices and drivers.
- **Wiring doesn't:** write a devicetree overlay for the new board's SPI/I2C buses, pins and interrupts, check the
  Kconfig options, and build into a fresh build folder.
- **Check the chip's limits:** flash and RAM layout, stack sizes, sleep and wake-up, DMA and cache rules.
- **Arm-only code doesn't:** CMSIS headers, inline Arm assembly, Cortex-M fault handlers, register names from an
  STM32 reference manual.
- **Check other ESP32 projects' chip before copying:** ESP32 (LX6), ESP32-S3 (LX7) and ESP32-C3/C6 (RISC-V) need
  different machine code and tools, even with the same Wi-Fi and BLE ideas. The Hacker News thread below is about an
  ESP32-C3 book, so a RISC-V chip. [7, 8]
- **Other languages:** the Rust example below targets the same LX7 with `espup` and `esp-generate`, and logs with
  `defmt`; the workshop uses C, west and `printk` over USB serial. [9]

## Resources

1. In this repo: [README](../../../../README.md), [setup-log](setup-log.md) (§15 f crashes, §19 books),
   [hardware notes](hardware.md); the workshop firmware [hacktorwatch/hacktor-workshop](https://github.com/hacktorwatch/hacktor-workshop).
2. Arm: [Cortex-M4 Technical Reference Manual](https://developer.arm.com/documentation/100166/latest/) and the
   [AAPCS32 calling convention](https://github.com/ARM-software/abi-aa/blob/main/aapcs32/aapcs32.rst).
3. Xtensa: [Xtensa ISA reference manual](https://dl.espressif.com/github_assets/espressif/xtensa-isa-doc/releases/download/latest/Xtensa.pdf)
   and the [Cadence Xtensa LX ISA summary](https://www.cadence.com/content/dam/cadence-www/global/en_US/documents/tools/silicon-solutions/compute-ip/isa-summary.pdf);
   the ESP32-S3 core configuration `core-isa.h` in `~/zephyrproject/modules/hal/espressif`.
4. [ESP32-S3 Technical Reference Manual](https://documentation.espressif.com/esp32-s3_technical_reference_manual_en.pdf)
   and Espressif's guide to the [built-in USB JTAG](https://docs.espressif.com/projects/esp-idf/en/latest/esp32s3/api-guides/jtag-debugging/configure-builtin-jtag.html).
5. Zephyr: [ESP32-S3-DevKitC board page](https://docs.zephyrproject.org/latest/boards/espressif/esp32s3_devkitc/doc/index.html)
   and the [application development guide](https://docs.zephyrproject.org/latest/develop/application/).
6. Nullcon Goa 2018, *Expanding exploitation beyond x86 and Arm, into the realm of Xtensa*, Carel van Rooyen and
   Philipp Promeuschel: [talk page](https://nullcon.net/talk/expanding-exploitation-beyond-x86-and-arm-into-the-realm-of-xtensa-a-comparative-short-study/),
   [slides (PDF)](https://nullcon.net/wp-content/uploads/2026/05/carel-nullcon-arm-vs-xtensa-exploitation-final.pdf),
   [recording](https://www.youtube.com/watch?v=DNl2ykqBB4U).
7. Espressif chip comparisons: [choosing a board](https://docs.espressif.com/projects/esp-techpedia/en/latest/esp-friends/get-started/board-selection.html)
   and [ESP32 / S2 / C3 / S3 compared](https://docs.espressif.com/projects/esp-idf/en/v5.0-rc1/esp32s3/hw-reference/chip-series-comparison.html).
8. [Hacker News discussion](https://news.ycombinator.com/item?id=36336112) of Espressif's *ESP32-C3 Wireless
   Adventure* book (2023): comments compare Espressif's Xtensa and RISC-V cores with Cortex-M and note Espressif's
   move to RISC-V.
9. [hello-esp32-s3-rust](https://github.com/wuhanstudio/hello-esp32-s3-rust): a Rust project for the ESP32-S3
   (Xtensa LX7) set up with `espup` and `esp-generate`, logging with `defmt`.
10. [awesome-esp32](https://github.com/s0lness/awesome-esp32): a list of ESP32 projects, frameworks and emulators
    (ESP-IDF, esp-hal, Espressif's QEMU, Wokwi). It has no Zephyr or debugging-probe entries.

### Videos

Not transcribed here; titles and channels as YouTube lists them.

- [Nullcon Goa 2018: Expanding Exploitation Beyond X86 And ARM](https://www.youtube.com/watch?v=DNl2ykqBB4U) (Nullcon): the talk behind [6].
- [ESP32 chip(s) Explained, in under 500 seconds!](https://www.youtube.com/watch?v=q3vsSNLqJ5g) (Hardware.ai): the ESP32 family.
- [Rust 嵌入式开发 - ESP32-S3 调试项目 (Xtensa LX7)](https://www.youtube.com/watch?v=kWLLkL8uvU8) (Han Wu, in Chinese): debugging the Rust project in [9].
- [Arm Cortex-M vs ESP32: Which is More Efficient?](https://www.youtube.com/watch?v=XJawv8xGtX4) (Gary Explains).
- [ESP32 Xtensa LX6 Architecture Made Easy](https://www.youtube.com/watch?v=UQIpr0cebFw) (Coreclassroomlearning): the original ESP32's LX6, the LX7's predecessor.
- [ARM Cortex-M vs Xtensa vs Harvard Architecture](https://www.youtube.com/watch?v=32zi-DzTAUQ) (Embedded Programmer).
