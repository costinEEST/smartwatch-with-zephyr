#!/usr/bin/env python3
"""Option 2: build the workshop firmware with the official Zephyr SDK 1.0.1, in a container.

Option 1, the normal way, is `west build` on the Mac with the SDK 0.17.4 GCC 12
(setup-log section 5). Use this only if that compiler misbehaves: it runs the same
`west build` inside a Linux container (image `hacktor-zephyr:sdk-1.0.1`, from
container/Containerfile) with SDK 1.0.1's GCC 14, the compiler the workshop asks for.

The container sees ~/zephyrproject at the same path as the Mac, so the build folder
can be flashed from the Mac with the usual `west flash` (USB can't reach a container
on macOS). The build goes to its own folder, build-hacktor-sdk101, so it never mixes
with the native build-hacktor.

Usage (stdlib only; run from the skill folder):
    python3 -I scripts/container_build.py               # incremental build
    python3 -I scripts/container_build.py --pristine    # clean build (after prj.conf/overlay changes)
    python3 -I scripts/container_build.py -- -t ram_report   # extra west build options after --
Then flash from the Mac (env.sh loaded):
    west flash -d build-hacktor-sdk101 --no-rebuild --esp-device /dev/cu.usbmodemXXXX
Setup and every manual command: references/setup-log.md section 17.
"""

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

WORKSPACE = Path.home() / "zephyrproject"
IMAGE = "localhost/hacktor-zephyr:sdk-1.0.1"
CONTAINER = "hacktor-build"
BOARD = "esp32s3_devkitc/esp32s3/procpu"
CONTAINERFILE_DIR = Path(__file__).resolve().parent.parent / "container"


def podman(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["podman", *args], capture_output=True, text=True, check=False
    )


def check_ready() -> None:
    """Fail early with the fix, instead of with a long Podman error."""
    if shutil.which("podman") is None:
        sys.exit("error: podman not found. See setup-log.md section 13.")
    if sys.platform == "darwin":
        state = podman("machine", "inspect", "--format", "{{.State}}").stdout.strip()
        if state != "running":
            sys.exit(
                f"error: the Podman VM is not running (state: {state or 'unknown'}).\n"
                "Start it with: podman machine start   (stop it later with: podman machine stop)"
            )
    if podman("image", "exists", IMAGE).returncode != 0:
        sys.exit(
            f"error: image {IMAGE} not found. Build it once (needs internet):\n"
            f"  podman build -t {IMAGE.removeprefix('localhost/')} {CONTAINERFILE_DIR}"
        )
    if not (WORKSPACE / ".west").is_dir():
        sys.exit(f"error: {WORKSPACE} is not a west workspace.")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument(
        "--app",
        default="hacktor-workshop",
        help="app folder, relative to ~/zephyrproject (default hacktor-workshop)",
    )
    p.add_argument(
        "--build-dir",
        default="build-hacktor-sdk101",
        help="build folder, relative to ~/zephyrproject (default build-hacktor-sdk101)",
    )
    p.add_argument(
        "-p", "--pristine", action="store_true", help="delete the build folder first"
    )
    p.add_argument(
        "extra",
        nargs=argparse.REMAINDER,
        help="after --: extra west build options, e.g. -t ram_report",
    )
    args = p.parse_args()
    check_ready()

    extra = args.extra[1:] if args.extra[:1] == ["--"] else args.extra
    ws = str(WORKSPACE)
    cmd = ["podman", "run", "--rm", "--init", "--name", CONTAINER]
    if sys.stdin.isatty():
        cmd.append("-it")  # so Ctrl-C reaches the build and stops it
    cmd += [
        # A build needs no internet: everything is in the image or the workspace. This proves it.
        "--network", "none",
        # Same path inside as outside, so paths in the build folder are valid on the Mac too.
        "-v", f"{ws}:{ws}",
        "-w", ws,
        IMAGE,
        "west", "build", "-b", BOARD, "-d", args.build_dir,
    ]  # fmt: skip
    if args.pristine:
        cmd += [
            "-p",
            "always",
        ]  # west's -p takes a value: a bare -p would swallow the app name
    cmd += [*extra, args.app]

    print(
        f"Building {args.app} with Zephyr SDK 1.0.1 in a container...", file=sys.stderr
    )
    code = subprocess.run(cmd, check=False).returncode
    if code == 0:
        print(
            "\nFlash from the Mac (env.sh loaded, in ~/zephyrproject):\n"
            f"  west flash -d {args.build_dir} --no-rebuild --esp-device /dev/cu.usbmodemXXXX",
            file=sys.stderr,
        )
    sys.exit(code)


if __name__ == "__main__":
    main()
