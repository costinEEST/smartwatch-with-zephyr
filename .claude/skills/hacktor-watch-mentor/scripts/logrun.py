#!/usr/bin/env python3
"""Run a command and save everything it prints to a log file with a meaningful name.

The output still appears in the terminal as usual. The log goes to ~/zephyrproject/logs/, named
DATE_TIME_STEP_LABEL.log, where STEP is the workshop step checked out in hacktor-workshop
(its git tag, plus "-dirty" when it has uncommitted changes), e.g.
    2026-12-12_143210_step-07-dirty_console.log
logs/latest_LABEL.log always points to the newest log with that label.

Interactive programs (the serial console, the emulator) keep working: in a terminal the
command runs under macOS's `script`, which records a terminal session. Without a terminal
(an AI agent's shell) the output is copied line by line instead. When the command ends,
colour codes and carriage returns are removed from the file, and your home folder
is written as ~, unless --raw is given.

Usage (stdlib only), from ~/zephyrproject after `source env.sh`:
    python3 -I PATH/scripts/logrun.py console -- python -m serial.tools.miniterm --dtr 0 --rts 0 PORT 115200
    python3 -I PATH/scripts/logrun.py build -- west build -b esp32s3_devkitc/esp32s3/procpu -d build-hacktor hacktor-workshop
    python3 -I PATH/scripts/logrun.py flash -- west flash -d build-hacktor --esp-device PORT
The exit code is the command's.
"""

import argparse
import datetime
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

HOME = Path.home()
DEFAULT_DIR = HOME / "zephyrproject" / "logs"
DEFAULT_REPO = HOME / "zephyrproject" / "hacktor-workshop"
# Terminal control sequences: colours (ESC [ ... m), cursor moves, charset switches, OSC titles.
ESCAPES = re.compile(
    r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[()][0-9A-Za-z]|\x1b[=>78]"
)


def git(repo: Path, *args: str) -> str:
    r = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=False
    )
    return r.stdout.strip() if r.returncode == 0 else ""


def workshop_step(repo: Path) -> tuple[str, str]:
    """Short name for the file ("step-07-dirty") and the full `git describe` for the header."""
    full = git(repo, "describe", "--tags", "--always", "--dirty")
    if not full:
        return "nostep", "not a git checkout: " + str(repo)
    tag = git(repo, "describe", "--tags", "--abbrev=0") or git(
        repo, "rev-parse", "--short", "HEAD"
    )
    if full.endswith("-dirty"):
        tag += "-dirty"
    return tag, full


def safe(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9.+-]+", "-", text).strip("-") or "run"


def clean(path: Path) -> None:
    text = path.read_bytes().decode("utf-8", errors="replace")
    text = ESCAPES.sub("", text).replace("\r\n", "\n")
    lines = [
        line.rsplit("\r", 1)[-1] for line in text.split("\n")
    ]  # keep what a \r overwrote last
    for n, line in enumerate(lines):  # apply backspaces typed at the shell prompt
        while (fixed := re.sub(r"[^\x08]\x08", "", line, count=1)) != line:
            line = fixed
        lines[n] = line.replace("\x08", "")
    text = "\n".join(lines)
    # Hide the macOS user name in paths, so a log can be published: /Users/NAME/x -> ~/x
    text = re.sub(re.escape(str(HOME)) + r"(?=/|\b)", "~", text)
    path.write_text(text, encoding="utf-8")


def new_log(folder: Path, stem: str, header: str) -> Path:
    """Create STEM.log, or STEM-2.log, STEM-3.log ... if a run in the same second took it.
    Mode "x" fails instead of overwriting, so two runs can never share a file."""
    for n in range(1, 1000):
        log = folder / (f"{stem}.log" if n == 1 else f"{stem}-{n}.log")
        try:
            with log.open("x", encoding="utf-8") as f:
                f.write(header)
            return log
        except FileExistsError:
            continue
    sys.exit(f"error: too many logs named {stem}*.log in {folder}")


def point_latest(latest: Path, log: Path) -> None:
    """Make latest_LABEL.log point to LOG. A new link is renamed over the old one, so readers
    always find either the previous log or the new one, never a missing link."""
    tmp = latest.with_name(f".{latest.name}.{os.getpid()}")
    tmp.unlink(missing_ok=True)
    tmp.symlink_to(log.name)
    os.replace(tmp, latest)


def run_in_terminal(cmd: list[str], log: Path) -> int:
    """`script` records what a terminal shows, so interactive programs behave as usual."""
    if (
        sys.platform == "darwin"
    ):  # BSD script: -a append, -e child's exit code, -F flush, -q quiet
        script = ["script", "-a", "-e", "-F", "-q", str(log), *cmd]
    else:  # util-linux script
        script = ["script", "-a", "-e", "-f", "-q", "-c", shlex.join(cmd), str(log)]
    proc = subprocess.Popen(script)
    while True:
        try:
            return proc.wait()
        except KeyboardInterrupt:
            continue  # Ctrl-C also reaches the command itself; wait for it to finish


def run_piped(cmd: list[str], log: Path) -> int:
    """No terminal: copy the output to the screen and the file as it arrives."""
    with log.open("ab") as f:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        assert proc.stdout is not None
        out = proc.stdout.fileno()
        screen = True  # False once the reader went away (`logrun.py ... | head`)
        try:
            for chunk in iter(lambda: os.read(out, 4096), b""):
                f.write(
                    chunk
                )  # the log first: it must stay complete whatever the screen does
                f.flush()
                if screen:
                    try:
                        sys.stdout.buffer.write(chunk)
                        sys.stdout.buffer.flush()
                    except BrokenPipeError:
                        screen = False  # keep draining the command into the log
        except KeyboardInterrupt:
            proc.terminate()
        if not screen:  # stop Python from failing again when it flushes stdout at exit
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return proc.wait()


def main() -> None:
    p = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0],
        epilog="Example: logrun.py console -- python -m serial.tools.miniterm --dtr 0 --rts 0 PORT 115200",
    )
    p.add_argument("label", help="what this run is: console, build, flash, emu, ...")
    p.add_argument(
        "--step", help="step name for the file, instead of asking git (step.py sets it)"
    )
    p.add_argument(
        "command", nargs=argparse.REMAINDER, help="after --: the command to run"
    )
    p.add_argument(
        "--dir",
        type=Path,
        default=DEFAULT_DIR,
        help=f"log folder (default {DEFAULT_DIR})",
    )
    p.add_argument(
        "--repo",
        type=Path,
        default=DEFAULT_REPO,
        help=f"workshop checkout for the step name (default {DEFAULT_REPO})",
    )
    p.add_argument(
        "--raw",
        action="store_true",
        help="keep colour codes and carriage returns in the file",
    )
    args = p.parse_args()

    cmd = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not cmd:
        p.error("give the command after --")

    if shutil.which(cmd[0]) is None:
        sys.exit(
            f"error: {cmd[0]} not found (did you `source ~/zephyrproject/env.sh`?)"
        )
    if args.step:
        step, describe = args.step, args.step
    else:
        step, describe = workshop_step(args.repo.expanduser())
    folder = args.dir.expanduser()
    folder.mkdir(parents=True, exist_ok=True)
    now = datetime.datetime.now()
    label = safe(args.label)
    header = (
        f"# command: {shlex.join(cmd)}\n# folder:  {os.getcwd()}\n"
        f"# step:    {describe}\n# started: {now:%Y-%m-%d %H:%M:%S}\n\n"
    )
    log = new_log(folder, f"{now:%Y-%m-%d_%H%M%S}_{safe(step)}_{label}", header)
    point_latest(folder / f"latest_{label}.log", log)

    print(f"logrun: saving to {log}", file=sys.stderr)
    try:
        code = (
            run_in_terminal(cmd, log)
            if sys.stdin.isatty() and sys.stdout.isatty()
            else run_piped(cmd, log)
        )
    except FileNotFoundError as e:
        sys.exit(f"error: {e.filename} not found")
    if not args.raw:
        clean(log)
    with log.open("a", encoding="utf-8") as f:
        f.write(
            f"\n# ended:   {datetime.datetime.now():%Y-%m-%d %H:%M:%S}, exit code {code}\n"
        )
    print(f"logrun: saved {log} (exit code {code})", file=sys.stderr)
    sys.exit(code)


if __name__ == "__main__":
    main()
