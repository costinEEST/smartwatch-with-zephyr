#!/usr/bin/env python3
"""Do each workshop step in its own folder, hacktor-workshop/steps/step-NN, with its logs inside.

steps/ is a git repository of its own (publish it as your GitHub repo); the organisers'
checkout around it stays untouched on main and hides steps/ from its `git status`.
Each step-NN folder is a complete app you can build. `start N` copies your step N-1
(without its logs, screenshots and NOTES.md) and merges in only what the organisers changed
between tags step-(N-1) and step-N: where you and they changed the same lines, their version
wins (like the guide's `git merge -X theirs`).

Usage (stdlib only), after `source ~/zephyrproject/env.sh`:
    python3 -I scripts/step.py init                  # once: create steps/ and its git repo
    python3 -I scripts/step.py start 1               # steps/step-01 from tag step-01
    python3 -I scripts/step.py start 2               # your step-01 + the official step-02 changes
    python3 -I scripts/step.py start 5 --fresh       # official step-05, none of your code
    python3 -I scripts/step.py build 2 [-p]          # west build into ~/zephyrproject/build-step-02
    python3 -I scripts/step.py flash 2 PORT          # west flash that build
    python3 -I scripts/step.py console 2 PORT        # serial console
    python3 -I scripts/step.py emu 2 [-- EMU ARGS]   # the emulator (scripts/emu.py)
    python3 -I scripts/step.py status                # which steps exist, built, last log
    python3 -I scripts/step.py share-logs 2          # redacted copies to publish, in step-02/logs-shared/
build, flash, console and emu save their output to steps/step-NN/logs/ (scripts/logrun.py).
Those raw logs stay out of git: they show your watch id, name, Wi-Fi network and IP addresses.
"""

import argparse
import datetime
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HOME = Path.home()
ZEPHYR = HOME / "zephyrproject"
SCRIPTS = Path(__file__).resolve().parent
BOARD = "esp32s3_devkitc/esp32s3/procpu"
UPSTREAM = "https://github.com/hacktorwatch/hacktor-workshop"
NOT_COPIED = {
    "logs",
    "logs-shared",
    "screenshots",
    "NOTES.md",
    "local.conf",
    "build",
}  # per-step things a new step doesn't inherit: they describe that step only
OUTPUTS = {
    "logs",
    "logs-shared",
    "screenshots",
    "NOTES.md",
    "build",
}  # not source: ignored when checking whether a build is up to date
# Settings from local.conf that identify you, as they appear in logs.
PRIVATE_SETTINGS = ["OWNER", "WATCH_ID", "WIFI_SSID", "WIFI_PSK", "MQTT_BROKER"]

GITIGNORE = """\
# Personal settings (Wi-Fi password, watch id): each step-NN/local.conf links to
# hacktor-workshop/local.conf. Never commit it.
local.conf
# Raw logs show your watch id, name, Wi-Fi network and IP addresses: publish only
# the redacted copies that `step.py share-logs N` writes to step-NN/logs-shared/.
step-*/logs/
build/
build-*/
.trash/
__pycache__/
.DS_Store
.vscode/
"""

README = """\
# Hacktor Watch workshop, step by step

My work from the ROSEdu workshop "Hacktor Watch: Build Apps for an Open-Hardware Smartwatch
with Zephyr" (2026-12-12). Each `step-NN/` folder is the watch firmware as I left it after that
step, with the console, build and flash logs of that step in `step-NN/logs-shared/` (personal
details such as the watch id, Wi-Fi network and IP addresses replaced by placeholders).

Based on [hacktorwatch/hacktor-workshop]({upstream}): each step started from the official
`step-NN` tag, with my changes on top. That code is licensed under the GNU GPL v3, and so is this
repository: see `LICENSE`. The changes from the official steps are mine.

## Two repositories

| Repository | What it holds |
|---|---|
| **hacktor-watch-steps** (this one) | The firmware I wrote: one folder per workshop step, each a complete Zephyr app, with its logs in `logs-shared/` and its screenshots in `screenshots/`. |
| **[smartwatch-with-zephyr](https://github.com/costinEEST/smartwatch-with-zephyr)** | Everything around it: the setup of the toolchain on an Intel Mac, a journal of the workshop day with every command, the code of each TODO explained and the output on the watch ([setup-log §24](https://github.com/costinEEST/smartwatch-with-zephyr/blob/main/.claude/skills/hacktor-watch-mentor/references/setup-log.md#24-workshop-day-step-by-step-2026-12-12)), an AI mentor skill, offline course pages, and the scripts that made this repo (`step.py`, `logrun.py`, `shell_send.py`). |

Each folder here was created with `step.py start N` from that repo: a copy of my previous step plus the official
changes of step N, so the folders also show how the firmware grew.

Build a step (Zephyr 4.4.0, board `{board}`):

```bash
west build -b {board} -d build-step-07 step-07
```
"""


def git(repo: Path, *args: str, check: bool = True) -> str:
    r = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=False
    )
    if check and r.returncode != 0:
        sys.exit(f"error: git {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout


def git_bytes(repo: Path, *args: str) -> bytes:
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, check=True
    ).stdout


def step_number(text: str) -> int:
    m = re.fullmatch(r"(?:step-?)?0*(\d{1,2})", text)
    if not m or not 1 <= int(m.group(1)) <= 99:
        raise argparse.ArgumentTypeError(f"not a step number: {text}")
    return int(m.group(1))


class Paths:
    def __init__(self, workshop: Path, builds: Path):
        self.workshop = workshop.expanduser()
        self.steps = self.workshop / "steps"
        self.builds = builds.expanduser()

    def tag(self, n: int) -> str:
        return f"step-{n:02d}"

    def folder(self, n: int) -> Path:
        return self.steps / self.tag(n)

    def build(self, n: int) -> Path:
        return self.builds / f"build-{self.tag(n)}"

    def need_step(self, n: int) -> Path:
        d = self.folder(n)
        if not d.is_dir():
            sys.exit(f"error: {d} doesn't exist. Start it first: step.py start {n}")
        return d


# --- init -------------------------------------------------------------------------------


def cmd_init(p: Paths, _args: argparse.Namespace) -> None:
    if not (p.workshop / ".git").exists():
        sys.exit(f"error: {p.workshop} is not the hacktor-workshop checkout")
    p.steps.mkdir(exist_ok=True)
    exclude = p.workshop / ".git" / "info" / "exclude"
    lines = exclude.read_text().splitlines() if exclude.exists() else []
    if "/steps/" not in lines:
        exclude.parent.mkdir(parents=True, exist_ok=True)
        with exclude.open("a") as f:
            f.write("\n# step.py: your own repository of workshop steps\n/steps/\n")
        print(f"hid steps/ from the workshop checkout ({exclude})")
    if not (p.steps / ".git").exists():
        git(p.steps, "init", "-q", "-b", "main")
        print(f"created a git repository in {p.steps}")
    for name, text in [
        (".gitignore", GITIGNORE),
        ("README.md", README.format(upstream=UPSTREAM, board=BOARD)),
    ]:
        f = p.steps / name
        if not f.exists():
            f.write_text(text)
            print(f"wrote {f}")
    if not (p.steps / "LICENSE").exists():
        shutil.copy(p.workshop / "LICENSE", p.steps / "LICENSE")
        print(f"copied the GPL v3 LICENSE to {p.steps}")
    print("Next: step.py start 1")


# --- start ------------------------------------------------------------------------------


def export_tag(p: Paths, tag: str, dest: Path) -> None:
    """Write the files of TAG into DEST (like a fresh checkout, without .git)."""
    archive = git_bytes(p.workshop, "archive", "--format=tar", tag)
    dest.mkdir(parents=True)
    subprocess.run(["tar", "-x", "-C", str(dest)], input=archive, check=True)


def changes(p: Paths, old: str, new: str) -> list[tuple[str, str, bool]]:
    """(status A/M/D, path, is_binary) for every file that differs between two tags."""
    binary = set()
    for line in git(
        p.workshop, "diff", "--numstat", "--no-renames", old, new
    ).splitlines():
        added, _deleted, path = line.split("\t", 2)
        if added == "-":
            binary.add(path)
    out = []
    for line in git(
        p.workshop, "diff", "--name-status", "--no-renames", old, new
    ).splitlines():
        status, path = line.split("\t", 1)
        out.append((status[0], path, path in binary))
    return out


def bring_in(p: Paths, old: str, new: str, dest: Path, prev: Path) -> None:
    """Apply the official changes OLD -> NEW to DEST (a copy of PREV), keeping the learner's own edits."""
    updated, merged, theirs_won, kept, missing = [], [], [], [], []
    partly_yours = []  # their version won some hunks, but other edits of yours are still there
    none_left = []  # their version won every hunk you had changed: the file is now theirs
    with tempfile.TemporaryDirectory() as tmp:
        base_f, theirs_f = Path(tmp) / "base", Path(tmp) / "theirs"
        for status, path, binary in changes(p, old, new):
            mine = dest / path
            base = (
                git_bytes(p.workshop, "show", f"{old}:{path}") if status != "A" else b""
            )
            if status == "D":
                if mine.exists() and mine.read_bytes() != base:
                    kept.append(
                        path
                    )  # removed officially, but you changed it: keep yours
                else:
                    mine.unlink(missing_ok=True)
                    updated.append(path)
                continue
            theirs = git_bytes(p.workshop, "show", f"{new}:{path}")
            if status == "M" and not mine.exists():
                missing.append(
                    path
                )  # you removed or renamed it: don't bring it back behind your back
                continue
            if not mine.exists() or mine.read_bytes() in (base, theirs) or binary:
                if mine.exists() and binary and mine.read_bytes() not in (base, theirs):
                    theirs_won.append(path)
                mine.parent.mkdir(parents=True, exist_ok=True)
                mine.write_bytes(theirs)
                updated.append(path)
                continue
            base_f.write_bytes(base)
            theirs_f.write_bytes(theirs)
            names = ["-L", "yours", "-L", old, "-L", new]
            trial = subprocess.run(
                [
                    "git",
                    "merge-file",
                    "-p",
                    *names,
                    str(mine),
                    str(base_f),
                    str(theirs_f),
                ],
                capture_output=True,
                check=False,
            )
            if (
                trial.returncode > 0
            ):  # both changed the same lines: the official version wins there
                subprocess.run(
                    [
                        "git",
                        "merge-file",
                        "--theirs",
                        *names,
                        str(mine),
                        str(base_f),
                        str(theirs_f),
                    ],
                    check=True,
                )
                theirs_won.append(path)
                if mine.read_bytes() != theirs:
                    partly_yours.append(path)
                else:
                    none_left.append(path)
            else:
                mine.write_bytes(trial.stdout)
                merged.append(path)
    print(
        f"official changes {old} -> {new}: {len(updated)} files taken as they are, {len(merged)} merged with yours"
    )
    for title, paths in [
        ("merged with your edits", merged),
        (
            "you and the organisers changed the same lines; their version won there",
            theirs_won,
        ),
        ("removed officially but kept, because you changed them", kept),
    ]:
        if paths:
            print(f"  {title}: {', '.join(paths)}")
    for path in partly_yours:
        official = f"git -C {p.workshop} show {new}:{path}"
        print(
            f"  WARNING: {path} is part yours, part theirs. Their version won where you both changed lines,"
            " but your other edits there were kept, and they may no longer build or fit (for example code"
            " whose #defines were in a part where theirs won). Compare it with the official file:\n"
            f"    {official} | diff - {dest / path}\n"
            f"  and to take the official file whole:\n    {official} > {dest / path}"
        )
    if none_left:
        print(
            f"  NOTE: nothing of yours is left in {', '.join(none_left)}: their version won on every line"
            " you changed. Fine for TODO solutions; anything else you had added there (a function, a"
            " #define your other files use) is gone. Compare with your previous step:"
        )
        for path in none_left:
            print(f"    diff {prev / path} {dest / path}")
    for path in missing:
        print(
            f"  CONFLICT: you removed or renamed {path}, and the organisers changed it in {new}. Their changes"
            f" are NOT applied. See them with:\n    git -C {p.workshop} diff {old} {new} -- {path}"
        )


def link_local_conf(p: Paths, dest: Path) -> None:
    link = dest / "local.conf"
    if not (link.is_symlink() or link.exists()):
        link.symlink_to(os.path.relpath(p.workshop / "local.conf", dest))
    check_local_conf(p, dest)


def conf_names(path: Path) -> set[str]:
    text = path.read_text() if path.exists() else ""
    return set(re.findall(r"^(CONFIG_\w+)=", text, re.M))


def check_local_conf(p: Paths, dest: Path) -> None:
    """local.conf is shared by all steps, but each step's Kconfig knows only some settings:
    one it doesn't know stops the build ("Aborting due to Kconfig warnings")."""
    conf = p.workshop / "local.conf"
    if not conf.exists():
        print(
            f"note: {conf} doesn't exist yet: the owner name stays the default 'hacker'."
        )
        print(
            f"      Create it from this step's example: cp {dest / 'local.conf.example'} {conf}"
        )
        return
    have, example = conf_names(conf), conf_names(dest / "local.conf.example")
    unknown, missing = sorted(have - example), sorted(example - have)
    if unknown:
        print(
            f"WARNING: {conf} sets {', '.join(unknown)}, which {dest.name} doesn't know: the build will"
        )
        print(
            "         fail. Comment those lines out (#) until the step whose local.conf.example has them."
        )
    if missing:
        print(
            f"note: {dest.name}'s local.conf.example has new settings: {', '.join(missing)}."
        )
        print(
            f"      Copy them from {dest / 'local.conf.example'} into {conf}, then build with -p."
        )


def list_todos(dest: Path, n: int) -> None:
    r = subprocess.run(
        [
            "grep",
            "-rn",
            f"TODO {n}\\.",
            "src",
            "app.overlay",
            "prj.conf",
            "CMakeLists.txt",
        ],
        cwd=dest,
        capture_output=True,
        text=True,
        check=False,
    )
    todos = r.stdout.strip()
    print(f"TODOs of step {n}:" if todos else f"no 'TODO {n}.' comments found")
    if todos:
        print(todos)


def cmd_start(p: Paths, args: argparse.Namespace) -> None:
    n = args.step
    if not (p.steps / ".git").exists():
        sys.exit("error: run `step.py init` first")
    tag, dest = p.tag(n), p.folder(n)
    if not git(p.workshop, "tag", "--list", tag).strip():
        sys.exit(f"error: the workshop repository has no tag {tag}")
    if dest.exists():
        if not args.replace:
            sys.exit(
                f"error: {dest} already exists. To start it over, add --replace (the old folder is kept in steps/.trash/)"
            )
        trash = p.steps / ".trash" / f"{tag}_{datetime.datetime.now():%Y-%m-%d_%H%M%S}"
        trash.parent.mkdir(exist_ok=True)
        dest.rename(trash)
        print(f"moved the old {tag} to {trash}")
    prev = p.folder(n - 1)
    if n == 1 or args.fresh or not prev.is_dir():
        if n > 1 and not args.fresh:
            print(f"no {prev.name} folder: starting from the official {tag}")
        export_tag(p, tag, dest)
        print(f"created {dest} from the official {tag}")
    else:

        def top_level(folder: str, names: list[str]) -> list[str]:
            return [x for x in names if x in NOT_COPIED] if Path(folder) == prev else []

        shutil.copytree(prev, dest, symlinks=True, ignore=top_level)
        print(f"created {dest} from your {prev.name}")
        bring_in(p, p.tag(n - 1), tag, dest, prev)
    if (
        p.build(n).exists()
    ):  # firmware of the folder that was just replaced: never flash it by mistake
        shutil.rmtree(p.build(n))
        print(
            f"removed the old build {p.build(n)}: it belonged to the previous {tag} folder"
        )
    link_local_conf(p, dest)
    list_todos(dest, n)
    print(f"Build: step.py build {n} -p   (first build of a step: -p)")


# --- build, flash, console, emu ------------------------------------------------------------


def logged(p: Paths, n: int, label: str, cmd: list[str]) -> None:
    """Run CMD through logrun.py, saving to steps/step-NN/logs/, and exit with its code."""
    dest = p.need_step(n)
    if shutil.which(cmd[0]) is None and not Path(cmd[0]).exists():
        sys.exit(f"error: {cmd[0]} not found. Did you `source ~/zephyrproject/env.sh`?")
    dirty = git(p.steps, "status", "--porcelain", "--", dest.name, check=False).strip()
    step = p.tag(n) + ("-dirty" if dirty else "")
    full = [
        sys.executable,
        "-I",
        str(SCRIPTS / "logrun.py"),
        "--dir",
        str(dest / "logs"),
        "--step",
        step,
        label,
        "--",
        *cmd,
    ]
    os.chdir(p.builds)
    os.execv(full[0], full)


def extra(args: argparse.Namespace) -> list[str]:
    rest = args.extra or []
    return rest[1:] if rest[:1] == ["--"] else rest


def cmd_build(p: Paths, args: argparse.Namespace) -> None:
    n = args.step
    cmd = ["west", "build", "-b", BOARD, "-d", str(p.build(n)), str(p.need_step(n))]
    logged(p, n, "build", cmd + (["-p"] if args.pristine else []) + extra(args))


def build_state(p: Paths, n: int) -> str:
    """'not built', 'out of date' (sources changed since, or built from another folder) or 'built'."""
    firmware = p.build(n) / "zephyr" / "zephyr.bin"
    if not firmware.exists():
        return "not built"
    cache = p.build(n) / "CMakeCache.txt"
    source = (
        re.search(r"^APPLICATION_SOURCE_DIR:\w+=(.*)$", cache.read_text(), re.M)
        if cache.exists()
        else None
    )
    if not source or Path(source.group(1)).resolve() != p.folder(n).resolve():
        return "out of date"
    built = firmware.stat().st_mtime
    for f in p.folder(n).rglob("*"):
        if (
            f.is_file()
            and not f.is_symlink()
            and f.relative_to(p.folder(n)).parts[0] not in OUTPUTS
            and f.stat().st_mtime > built
        ):
            return "out of date"
    return "built"


def cmd_flash(p: Paths, args: argparse.Namespace) -> None:
    n = args.step
    state = build_state(p, n)
    if state != "built":
        sys.exit(
            f"error: the firmware of {p.tag(n)} is {state}. Build first: step.py build {n}"
        )
    cmd = [
        "west",
        "flash",
        "-d",
        str(p.build(n)),
        "--esp-device",
        args.port,
        *extra(args),
    ]
    logged(p, n, "flash", cmd)


def cmd_console(p: Paths, args: argparse.Namespace) -> None:
    cmd = [
        "python",
        "-m",
        "serial.tools.miniterm",
        "--dtr",
        "0",
        "--rts",
        "0",
        args.port,
        "115200",
    ]
    logged(p, args.step, "console", cmd)


def cmd_emu(p: Paths, args: argparse.Namespace) -> None:
    n = args.step
    state = build_state(p, n)
    if state != "built":
        sys.exit(
            f"error: the firmware of {p.tag(n)} is {state}. Build first: step.py build {n}"
        )
    cmd = [
        sys.executable,
        "-I",
        str(SCRIPTS / "emu.py"),
        "--build",
        str(p.build(n)),
        *extra(args),
    ]
    logged(p, n, "emu", cmd)


def private_values(p: Paths) -> dict[str, str]:
    """The values in local.conf that identify you, e.g. {'WIFI_SSID': 'UPB-Guest'}."""
    conf = p.workshop / "local.conf"
    text = conf.read_text() if conf.exists() else ""
    out = {}
    for name in PRIVATE_SETTINGS:
        m = re.search(rf'^CONFIG_HACKTOR_{name}="(.*)"', text, re.M)
        if m and m.group(1):
            out[name] = m.group(1)
    return out


def redact(text: str, values: dict[str, str]) -> tuple[str, int]:
    count = 0
    for name, value in sorted(
        values.items(), key=lambda kv: -len(kv[1])
    ):  # longest first
        # whole words only, so a short id like "w07" doesn't hit "w0712"
        text, k = re.subn(
            rf"(?<!\w){re.escape(value)}(?!\w)", f"<{name.lower()}>", text
        )
        count += k
    # logrun.py writes ~ for the home folder, but not into the log of a run that was stopped
    text, k = re.subn(re.escape(str(HOME)) + r"(?=/|\b)", "~", text)
    count += k
    for pattern, placeholder in [
        (r"\b(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}\b", "<mac>"),
        (r"\b(?:\d{1,3}\.){3}\d{1,3}\b", "<ip>"),
        (
            r"\bw[0-9a-f]{6}\b",
            "<watch_id>",
        ),  # the id made from the MAC when local.conf has none
    ]:
        text, k = re.subn(pattern, placeholder, text)
        count += k
    return text, count


def cmd_share_logs(p: Paths, args: argparse.Namespace) -> None:
    dest = p.need_step(args.step)
    logs = (
        sorted(f for f in (dest / "logs").glob("2*.log") if not f.is_symlink())
        if (dest / "logs").is_dir()
        else []
    )
    if not logs:
        sys.exit(f"no logs in {dest / 'logs'} yet")
    out = dest / "logs-shared"
    out.mkdir(exist_ok=True)
    values = private_values(p)
    for log in logs:
        text, count = redact(log.read_text(encoding="utf-8", errors="replace"), values)
        (out / log.name).write_text(text, encoding="utf-8")
        print(f"{out.name}/{log.name}: {count} replaced")
    print(
        f"Replaced: your local.conf values ({', '.join(values) or 'none set'}), MAC and IP addresses,"
        " your home folder.\n"
        f"Read the files in {out} before committing: anything else you typed at the console is in there as is."
    )


def cmd_status(p: Paths, _args: argparse.Namespace) -> None:
    folders = sorted(p.steps.glob("step-[0-9][0-9]")) if p.steps.is_dir() else []
    if not folders:
        print(
            f"no steps yet in {p.steps}. Start with: step.py init, then step.py start 1"
        )
        return
    for d in folders:
        n = int(d.name[5:])
        built = build_state(p, n)
        logs = sorted((d / "logs").glob("2*.log")) if (d / "logs").is_dir() else []
        changed = git(
            p.steps, "status", "--porcelain", "--", d.name, check=False
        ).strip()
        print(
            f"{d.name}  {built:11}  {'uncommitted changes' if changed else 'committed':19}  "
            f"last log: {logs[-1].name if logs else '-'}"
        )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument(
        "--workshop",
        type=Path,
        default=ZEPHYR / "hacktor-workshop",
        help="the organisers' checkout",
    )
    ap.add_argument(
        "--builds",
        type=Path,
        default=ZEPHYR,
        help="where build-step-NN folders go (default ~/zephyrproject)",
    )
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("init", help="create steps/ and its git repository")
    s = sub.add_parser("start", help="create steps/step-NN")
    s.add_argument("step", type=step_number)
    s.add_argument(
        "--fresh",
        action="store_true",
        help="the official step only, without your earlier code",
    )
    s.add_argument(
        "--replace",
        action="store_true",
        help="start over an existing folder (old one goes to steps/.trash/)",
    )
    for name, help_text in [
        ("build", "west build"),
        ("flash", "west flash"),
        ("console", "serial console"),
        ("emu", "emulator"),
    ]:
        c = sub.add_parser(
            name, help=help_text + ", saving the output to steps/step-NN/logs/"
        )
        c.add_argument("step", type=step_number)
        if name in ("flash", "console"):
            c.add_argument("port", help="e.g. /dev/cu.usbmodem1101")
        if name == "build":
            c.add_argument(
                "-p", "--pristine", action="store_true", help="build from scratch"
            )
        c.add_argument(
            "extra",
            nargs=argparse.REMAINDER,
            help="after --: more options for the tool",
        )
    sub.add_parser("status", help="list the steps")
    sl = sub.add_parser(
        "share-logs",
        help="copy a step's logs to logs-shared/ with personal details replaced",
    )
    sl.add_argument("step", type=step_number)
    args = ap.parse_args()
    p = Paths(args.workshop, args.builds)
    {
        "init": cmd_init,
        "start": cmd_start,
        "build": cmd_build,
        "flash": cmd_flash,
        "console": cmd_console,
        "emu": cmd_emu,
        "status": cmd_status,
        "share-logs": cmd_share_logs,
    }[args.command](p, args)


if __name__ == "__main__":
    main()
