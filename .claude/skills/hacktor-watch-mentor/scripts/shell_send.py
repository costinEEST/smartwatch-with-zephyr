#!/usr/bin/env python3
"""Type commands into the watch's Zephyr shell and print what comes back, without a terminal.

miniterm (the interactive console) needs a terminal. This sends each command, waits for the
reply and prints everything the watch said, so a run can be scripted, logged and documented.
It needs pyserial, which is in the Zephyr venv: run it with the venv's `python` after
`source ~/zephyrproject/env.sh` (not `python3 -I`, which skips the venv).

Opening the port restarted the watch on 2026-12-12 even with DTR and RTS off
(rst:0x15 USB_UART_CHIP_RESET), so the boot messages usually come first.

Usage:
    python scripts/shell_send.py PORT "kernel uptime" "hello"
    python3 -I scripts/logrun.py console -- python scripts/shell_send.py PORT hello   # and save it
An empty command ("") just presses Enter.
"""

import argparse
import sys
import time

try:
    import serial  # ty: ignore[import-not-found]  # in the Zephyr venv, not the repo's tooling venv
except ImportError:
    sys.exit(
        "error: pyserial not found. Run `source ~/zephyrproject/env.sh` and use `python`, not `python3 -I`"
    )


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("port", help="e.g. /dev/cu.usbmodem14201")
    p.add_argument("commands", nargs="*", help="shell commands, one argument each")
    p.add_argument(
        "--wait",
        type=float,
        default=1.5,
        help="seconds to collect output after each command (default 1.5)",
    )
    p.add_argument(
        "--boot",
        type=float,
        default=1.5,
        help="seconds to collect output before the first command",
    )
    args = p.parse_args()

    s = serial.Serial()
    s.port, s.baudrate, s.timeout = args.port, 115200, 0.2
    # Ask the port not to reset the watch on open (it may still, see above).
    s.dtr = False
    s.rts = False
    try:
        s.open()
    except serial.SerialException as e:
        sys.exit(f"error: {e}")

    def collect(seconds: float) -> None:
        end = time.time() + seconds
        while time.time() < end:
            data = s.read(4096)
            if data:
                sys.stdout.write(data.decode("utf-8", "replace"))
                sys.stdout.flush()

    collect(args.boot)
    for command in args.commands:
        s.write(command.encode() + b"\r")
        collect(args.wait)
    s.close()
    print()


if __name__ == "__main__":
    main()
