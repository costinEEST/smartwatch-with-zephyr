#!/usr/bin/env python3
"""Run a Hacktor Watch Zephyr build in Espressif's ESP32-S3 emulator (esp-emu).

No watch needed for: the boot log, the Zephyr shell (console in and out),
I2C register work against a fake chip (workshop step 7), and Wi-Fi.
NOT emulated: the GC9A01 screen, CST816 touch, DRV2605 haptics and the
MAX17048 battery gauge. The firmware logs "init failed (-14)" for those and
carries on, so steps 2-6, 8, 9 and 11 can't be checked visually here.

esp-emu has no Intel-Mac build, so this runs its Linux x86_64 build in a
Podman container. See references/setup-log.md section 12 for the install.

Usage (stdlib only):
    python3 -I scripts/emu.py                          # interactive console; stop: Ctrl-C
    python3 -I scripts/emu.py --fake-imu 42            # + fake LSM6DSL with 42 steps
    python3 -I scripts/emu.py --build DIR              # another build folder
    python3 -I scripts/emu.py --seconds 60 -- --inject-on 'hacktor:~$' --inject 'app\\r'
                                                       # scripted run, stops after 60 s
    python3 -I scripts/emu.py --log                    # also save the output (scripts/logrun.py)
Anything after `--` goes to esp-emu unchanged (see `esp-emu --help`).
If the emulator ever keeps running: `podman stop hacktor-emu`.
"""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

HOME = Path.home()
DEFAULT_BUILD = HOME / "zephyrproject" / "build-hacktor"
DEFAULT_EMU_DIR = HOME / "zephyr-toolchains" / "esp-emu-1.5.0-x86_64-unknown-linux-gnu"
IMAGE = "docker.io/library/debian:stable-slim"
CONTAINER = "hacktor-emu"
MIB = 1024 * 1024

# The watch's I2C bus is Zephyr's i2c1 = ESP32-S3 hardware port 1. The LSM6DSL sits at 0x6a.
LSM6DSL_ADDR = 0x6A
WHO_AM_I, WHO_AM_I_VALUE = 0x0F, 0x6A
STEP_COUNTER_L, STEP_COUNTER_H = 0x4B, 0x4C


def flash_image(build: Path) -> Path:
    """Zephyr's ESP32-S3 'simple boot' zephyr.bin belongs at flash offset 0.
    esp-emu wants a whole flash image, so pad it with 0xFF (erased flash) to 2 MiB or more."""
    app = build / "zephyr" / "zephyr.bin"
    if not app.exists():
        sys.exit(f"error: {app} not found. Build first: west build -d {build} ...")
    data = app.read_bytes()
    size = 2 * MIB
    while size < len(data):
        size *= 2
    out = build / "zephyr" / "emu-flash.bin"
    out.write_bytes(data + b"\xff" * (size - len(data)))
    return out


def fake_imu(steps: int) -> str:
    """A register-file device that answers like an LSM6DSL: right chip id, given step count."""
    if not 0 <= steps <= 0xFFFF:
        sys.exit("error: --fake-imu takes 0..65535 steps")
    regs = {
        WHO_AM_I: WHO_AM_I_VALUE,
        STEP_COUNTER_L: steps & 0xFF,
        STEP_COUNTER_H: steps >> 8,
    }
    preset = ",".join(f"reg=0x{r:02x}=0x{v:02x}" for r, v in regs.items())
    return f"1:0x{LSM6DSL_ADDR:02x},{preset}"


def check_vm() -> None:
    """On macOS, containers run inside the Podman VM ("podman machine"). It doesn't start
    on its own after a reboot, so say how to start it instead of failing with a Podman error."""
    if sys.platform != "darwin":
        return  # on Linux, Podman runs containers directly, with no VM
    state = subprocess.run(
        ["podman", "machine", "inspect", "--format", "{{.State}}"],
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()
    if state != "running":
        sys.exit(
            f"error: the Podman VM is not running (state: {state or 'unknown'}).\n"
            "Start it with: podman machine start   (stop it later with: podman machine stop)"
        )


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument(
        "--build",
        type=Path,
        default=DEFAULT_BUILD,
        help=f"build folder (default {DEFAULT_BUILD})",
    )
    p.add_argument(
        "--fake-imu",
        type=int,
        metavar="STEPS",
        help="add a fake LSM6DSL with this step count",
    )
    p.add_argument(
        "--seconds",
        type=int,
        help="stop the container after this many seconds (scripted runs)",
    )
    p.add_argument(
        "--emu-dir",
        type=Path,
        default=DEFAULT_EMU_DIR,
        help="folder holding the esp-emu binary",
    )
    p.add_argument(
        "--log",
        nargs="?",
        const="emu",
        metavar="LABEL",
        help="also save the output to ~/zephyrproject/logs/ via logrun.py (label default: emu)",
    )
    p.add_argument(
        "extra", nargs=argparse.REMAINDER, help="after --: extra esp-emu arguments"
    )
    args = p.parse_args()

    if shutil.which("podman") is None:
        sys.exit(
            "error: podman not found (brew install podman; podman machine init; podman machine start)"
        )
    check_vm()
    if not (args.emu_dir / "esp-emu").exists():
        sys.exit(
            f"error: {args.emu_dir}/esp-emu not found. See setup-log.md section 12."
        )

    image = flash_image(args.build.expanduser())
    extra = args.extra[1:] if args.extra[:1] == ["--"] else args.extra

    cmd = ["podman", "run", "--rm", "--init", "--name", CONTAINER]
    if sys.stdin.isatty() and args.seconds is None:
        cmd.append("-it")  # interactive: what you type goes to the watch's shell
    if args.seconds is not None:
        cmd += ["--timeout", str(args.seconds)]
    cmd += [
        "-v", f"{args.emu_dir}:/emu:ro",
        "-v", f"{image.parent}:/fw:ro",
        IMAGE,
        "/emu/esp-emu",
        "--chip", "esp32s3",
        "--firmware", f"/fw/{image.name}",
        # "auto" follows the firmware onto the USB Serial/JTAG port. "usb-jtag" stalls before the prompt.
        "--console", "auto",
        "--net", "user,net=10.0.2.0/24",
    ]  # fmt: skip
    if args.fake_imu is not None:
        cmd += ["--i2c-dev", fake_imu(args.fake_imu)]
    cmd += extra

    print(
        "Starting esp-emu. Stop with Ctrl-C, or from another terminal: podman stop hacktor-emu",
        file=sys.stderr,
    )
    if args.log:
        logrun = Path(__file__).resolve().with_name("logrun.py")
        cmd = [sys.executable, "-I", str(logrun), args.log, "--", *cmd]
    os.execvp(cmd[0], cmd)


if __name__ == "__main__":
    main()
