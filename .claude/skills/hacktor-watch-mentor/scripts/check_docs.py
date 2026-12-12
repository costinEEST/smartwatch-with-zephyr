#!/usr/bin/env python3
"""Check that the commands written in the docs are real and still right.

It reads every ```bash block in README.md, SKILL.md and references/*.md, so it
follows the docs when they change. Four levels:

  1  static     every program exists, every subcommand and flag is real (asked
                from the tool's own --help), bash syntax, local links and paths
  2  outputs    harmless read-only commands that say what they print
                (`west --version  # → v1.5.0`) are run, and the output compared
  3  fresh      the "whole setup as one block" (setup-log §16) replayed from
                scratch in a throwaway Ubuntu container: needs the Podman VM,
                internet, ~10 GB inside the VM and ~15 minutes
  4  emulator   the watch-side commands: the Zephyr shell commands from the docs
                typed into the `solution` firmware in esp-emu (with fake I2C chips),
                and the documented esptool / west flash commands run against
                esp-emu's download mode over a socket instead of USB

Nothing here changes the Mac: commands that install, delete or write are only
checked at level 1, and listed as "manual" if no level can run them.

Usage (stdlib only; from the skill folder):
    python3 -I scripts/check_docs.py                # levels 1 and 2 (seconds, no VM)
    python3 -I scripts/check_docs.py --levels 1,2,4 # + emulator (VM running, a solution build)
    python3 -I scripts/check_docs.py --levels all   # + fresh install (long)
    python3 -I scripts/check_docs.py -v             # also list what passed
Exit code 1 if anything failed. Explained in references/setup-log.md section 18.
"""

import argparse
import contextlib
import os
import re
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
ROOT = SKILL.parent.parent.parent  # the repo
HOME = Path.home()
WORKSPACE = HOME / "zephyrproject"
ENV_SH = WORKSPACE / "env.sh"
EMU_DIR = HOME / "zephyr-toolchains" / "esp-emu-1.5.0-x86_64-unknown-linux-gnu"
EMU_IMAGE = "docker.io/library/debian:stable-slim"
# Temporary files of one run (flash images, the level 3 script and log). Made on first use.
_SCRATCH: list[Path] = []


def scratch() -> Path:
    if not _SCRATCH:
        _SCRATCH.append(Path(tempfile.mkdtemp(prefix="hacktor-check-docs-")))
    return _SCRATCH[0]


DOCS = [
    ROOT / "README.md",
    SKILL / "SKILL.md",
    *sorted((SKILL / "references").glob("*.md")),
    SKILL / "references" / "datasheets" / "README.md",
]
RUNTIME = ("~/zephyrproject/logs/",)  # folders that appear only after a script runs
PLACEHOLDER = re.compile(r"XXXX|<[^>]*>|…|\.\.\.|\$\{?(?!HOME\b)[A-Z_]+")
BUILTINS = {"cd", "source", ".", "export", "echo", "printf", "set", "test", "[", "time", "true", "false", "exec"}  # fmt: skip
# Tools whose subcommands and flags are checked against their own help.
HELP_FLAG = {"west": "-h", "esptool": "-h", "git": "-h", "uv": "--help", "gh": "--help", "podman": "--help", "brew": "--help"}  # fmt: skip
# Read-only commands that level 2 may run (matched against the whole simple command).
SAFE = [
    r"west --version", r"west list\b.*", r"esptool version", r"(python3?|cmake|dtc|uv) --version",
    r"cat [^|;&>]+", r"grep [^|;&>]+", r"du -sh [^|;&>]+", r"ls [^|;&>]+",
    r"git (-C \S+ )?(status|describe|tag|log|rev-parse)\b[^>]*",
    r"podman machine (inspect|list)\b.*", r"podman (ps|images|system df)\b.*", r"\S+-gcc --version", r"pdftoppm -v",
]  # fmt: skip
HISTORY = (
    "at the time",
    "then:",
)  # an expected output marked like this is history: not re-run


# ---------------------------------------------------------------- results
@dataclass
class Result:
    level: str
    status: str  # PASS FAIL WARN MANUAL SKIP
    where: str
    what: str
    detail: str = ""


@dataclass
class Report:
    results: list[Result] = field(default_factory=list)

    def add(self, level, status, where, what, detail=""):
        self.results.append(Result(level, status, where, what, detail))

    def show(self, verbose: bool) -> int:
        order = ["FAIL", "WARN", "MANUAL", "SKIP", "PASS"]
        for r in sorted(self.results, key=lambda r: (r.level, order.index(r.status))):
            if r.status == "PASS" and not verbose:
                continue
            print(f"[{r.level}] {r.status:6} {r.where}  {r.what}")
            if r.detail:
                for line in r.detail.strip().splitlines()[:8]:
                    print(f"           {line}")
        print("\nSummary:")
        for level in sorted({r.level for r in self.results}):
            counts = {
                s: sum(r.level == level and r.status == s for r in self.results)
                for s in order
            }
            print(
                f"  level {level}: "
                + ", ".join(f"{n} {s.lower()}" for s, n in counts.items() if n)
            )
        return 1 if any(r.status == "FAIL" for r in self.results) else 0


# ---------------------------------------------------------------- reading the docs
@dataclass
class Cmd:
    doc: Path
    line: int
    text: str  # one logical line, comments removed
    expect: str | None  # what `# → ...` on the same line says it prints
    cwd: Path | None
    block: str  # the whole block, for bash -n

    @property
    def where(self) -> str:
        return f"{self.doc.relative_to(ROOT)}:{self.line}"


def bash_blocks(doc: Path):
    """Yield (first line number, lines) for every ```bash block."""
    lines = doc.read_text(encoding="utf-8").splitlines()
    i = 0
    while i < len(lines):
        if lines[i].strip() == "```bash":
            start, body = i + 2, []
            i += 1
            while i < len(lines) and lines[i].strip() != "```":
                body.append(lines[i])
                i += 1
            yield start, body
        i += 1


def strip_comment(line: str) -> tuple[str, str | None]:
    """Split a line into code and the `# → expected` text, minding quotes."""
    quote = None
    for i, ch in enumerate(line):
        if quote:
            if ch == quote:
                quote = None
        elif ch in "'\"":
            quote = ch
        elif ch == "#" and (i == 0 or line[i - 1] in " \t"):
            comment = line[i + 1 :].strip()
            expect = comment[1:].strip() if comment.startswith("→") else None
            return line[:i].rstrip(), expect
    return line.rstrip(), None


def read_commands() -> list[Cmd]:
    cmds: list[Cmd] = []
    for doc in DOCS:
        if not doc.exists():
            continue
        cwd: Path | None = (
            ROOT if doc.name == "README.md" and doc.parent == ROOT else None
        )
        if doc.name == "SKILL.md":
            cwd = SKILL
        for start, body in bash_blocks(doc):
            block = "\n".join(body)
            i = 0
            while i < len(body):
                first = start + i
                code, expect = strip_comment(body[i])
                while code.endswith("\\") and i + 1 < len(body):  # continuation lines
                    i += 1
                    more, more_expect = strip_comment(body[i])
                    code = code[:-1] + " " + more.strip()
                    expect = expect or more_expect
                i += 1
                if not code.strip():
                    continue
                cmds.append(Cmd(doc, first, code.strip(), expect, cwd, block))
                cwd = track_cd(code, cwd)
    return cmds


def expand(path: str, cwd: Path | None) -> Path | None:
    path = path.replace("$HOME", str(HOME))
    p = Path(path).expanduser()
    if p.is_absolute():
        return p
    if cwd and (cwd / p).exists():
        return cwd / p
    # README commands like `cd .claude/skills/...` are meant from the repo root
    return ROOT / p if (ROOT / p).exists() else (cwd / p if cwd else None)


def track_cd(code: str, cwd: Path | None) -> Path | None:
    for simple in split_simple(code):
        if simple and simple[0] == "cd":
            cwd = expand(simple[1], cwd) if len(simple) > 1 else HOME
    return cwd


SUBST = re.compile(r"\$\(([^()]*)\)")
REDIRECT = re.compile(r"\s\d*(>>?|<)&?\s*\S+")


def split_simple(code: str) -> list[list[str]]:
    """'a && b | c' -> [[a...], [b...], [c...]]; $(...) becomes its own command too."""
    inner = SUBST.findall(code)
    code = SUBST.sub("__SUBST__", code)
    code = REDIRECT.sub(" ", code)
    lex = shlex.shlex(code, posix=True, punctuation_chars="();<>|&")
    lex.whitespace_split = True
    lex.commenters = ""
    try:
        tokens = list(lex)
    except ValueError:
        return []
    out, cur = [], []
    for t in tokens:
        if t in {"&&", "||", ";", "|", "&", "(", ")"}:
            if cur:
                out.append(cur)
            cur = []
        else:
            cur.append(t)
    if cur:
        out.append(cur)
    for c in inner:
        out += split_simple(c)
    # drop leading VAR=value assignments
    return [
        s[next((i for i, t in enumerate(s) if not re.match(r"^\w+=", t)), len(s)) :]
        for s in out
    ]


# ---------------------------------------------------------------- running things
_ENV: dict[str, str] | None = None


def env() -> dict[str, str]:
    """The environment of a terminal that ran `source ~/zephyrproject/env.sh`."""
    global _ENV
    if _ENV is None:
        out = subprocess.run(
            ["bash", "-c", f"source {shlex.quote(str(ENV_SH))} >/dev/null 2>&1; env -0"],
            capture_output=True, check=False,
        ).stdout  # fmt: skip
        _ENV = dict(kv.split("=", 1) for kv in out.decode().split("\0") if "=" in kv)
    return _ENV


def run(cmd, cwd=None, timeout=60, extra_env=None, shell=False):
    e = dict(env(), **(extra_env or {}))
    try:
        p = subprocess.run(
            cmd, cwd=cwd, env=e, capture_output=True, text=True, timeout=timeout,
            check=False, shell=shell, executable="/bin/bash" if shell else None,
        )  # fmt: skip
        return p.returncode, p.stdout + p.stderr
    except subprocess.TimeoutExpired:
        return 124, f"timed out after {timeout} s"
    except OSError as ex:
        return 127, str(ex)


_HELP: dict[tuple[str, ...], tuple[bool, str]] = {}


def help_text(prog: str, path: tuple[str, ...]) -> tuple[bool, str]:
    key = (prog, *path)
    if key not in _HELP:
        code, out = run([prog, *path, HELP_FLAG[prog]], cwd=WORKSPACE, timeout=30)
        ok = code == 0 or (prog == "git" and code == 129 and "usage: git" in out)
        if prog == "git" and path and "is not a git command" in out:
            ok = False
        _HELP[key] = (ok, out)
    return _HELP[key]


# How a help text says "this command only groups subcommands" (cobra, clap, gh).
GROUP = re.compile(
    r"^(Available Commands|Commands|CORE COMMANDS|[A-Z ]+COMMANDS):?\s*$", re.M
)
FLAG_IN_HELP = re.compile(r"(?<![\w-])(-{1,2}[A-Za-z0-9][\w-]*)")


def known_flags(text: str) -> set[str]:
    # git writes "--[no-]depth": both --depth and --no-depth are valid
    text = re.sub(r"--\[no-\]([\w-]+)", r"--\1 --no-\1", text)
    return set(FLAG_IN_HELP.findall(text))


def flag_ok(flag: str, flags: set[str]) -> bool:
    flag = flag.split("=", 1)[0]
    if flag in flags or re.fullmatch(r"-\d+", flag):
        return True
    # combined short flags: -it, -sb
    return bool(re.fullmatch(r"-[A-Za-z]{2,}", flag)) and all(
        f"-{c}" in flags for c in flag[1:]
    )


_WHICH: dict[str, bool] = {}


def exists_on_path(prog: str) -> bool:
    if prog not in _WHICH:
        # "${CROSS_COMPILE}addr2line": let bash expand the variable (env.sh is loaded by run)
        quoted = (
            f'"{prog}"' if re.fullmatch(r"[\w${}./-]+", prog) else shlex.quote(prog)
        )
        code, _ = run(["bash", "-c", f"command -v {quoted}"])
        _WHICH[prog] = code == 0
    return _WHICH[prog]


# ---------------------------------------------------------------- level 1
CREATES = {"mkdir", "tar", "rm", "mv", "cp", "wget", "curl", "touch", "ln", "less"}


def check_static(cmds: list[Cmd], rep: Report) -> None:
    seen_blocks: set[str] = set()
    for c in cmds:
        if c.block not in seen_blocks:
            seen_blocks.add(c.block)
            p = subprocess.run(
                ["bash", "-n"],
                input=c.block,
                capture_output=True,
                text=True,
                check=False,
            )
            if p.returncode:
                rep.add("1", "FAIL", c.where, "bash syntax of this block", p.stderr)
        cwd = c.cwd
        for simple in split_simple(c.text):
            if simple and simple[0] == "cd":  # `cd X && cmd` on one line
                cwd = expand(simple[1], cwd) if len(simple) > 1 else HOME
            if not simple or simple[0] in BUILTINS or simple[0] == "__SUBST__":
                continue
            check_one(Cmd(c.doc, c.line, c.text, c.expect, cwd, c.block), simple, rep)


def check_one(c: Cmd, simple: list[str], rep: Report) -> None:
    prog, args = simple[0], simple[1:]
    shown = " ".join(simple)
    if "/" in prog:  # ./tool or a full path
        p = expand(prog, c.cwd)
        if p is None or PLACEHOLDER.search(prog):
            rep.add("1", "SKIP", c.where, shown, "relative program, folder unknown")
        elif p.exists():
            rep.add("1", "PASS", c.where, shown)
        else:
            rep.add("1", "WARN", c.where, shown, f"{p} doesn't exist (yet?)")
        return
    if not exists_on_path(prog):
        rep.add(
            "1",
            "FAIL",
            c.where,
            shown,
            f"program '{prog}' not found (with env.sh loaded)",
        )
        return
    problems: list[str] = []
    if prog in HELP_FLAG:
        problems += check_tool(prog, args)
    elif prog in {"python", "python3"}:
        problems += check_python(args, c.cwd)
    problems += check_paths(prog, args, c.cwd)
    if any(p.startswith("FAIL") for p in problems):
        rep.add("1", "FAIL", c.where, shown, "\n".join(problems))
    elif problems:
        rep.add("1", "WARN", c.where, shown, "\n".join(problems))
    else:
        rep.add("1", "PASS", c.where, shown)


def check_tool(prog: str, args: list[str]) -> list[str]:
    ok, root_help = help_text(prog, ())
    if not ok:
        return [f"FAIL: '{prog} {HELP_FLAG[prog]}' doesn't work"]
    path: tuple[str, ...] = ()
    helps = [root_help]
    # Find the subcommand path: a word is a subcommand if its help differs from its parent's.
    words = [a for a in args if not a.startswith("-") and not PLACEHOLDER.search(a)]
    for w in words[:4]:
        if w == "__SUBST__" or "/" in w or ("." in w and prog != "esptool"):
            if path:
                break
            continue
        ok, text = help_text(prog, (*path, w))
        if ok and text != helps[-1]:
            path += (w,)
            helps.append(text)
        elif path:
            if GROUP.search(
                helps[-1]
            ):  # a group of subcommands: the next word must be one
                return [f"FAIL: '{prog} {' '.join(path)}' has no subcommand '{w}'"]
            break
    if prog in {"podman", "gh", "uv", "git", "west", "esptool"} and not path and words:
        return [f"FAIL: no valid subcommand found in: {' '.join(words[:3])}"]
    if prog == "west" and path[:1] in {("flash",), ("debug",)}:
        helps.append(runner_help(path[0], args))
    flags = set().union(*(known_flags(h) for h in helps))
    bad = []
    for a in stop_at_wrapped(prog, path, args, flags):
        if a == "--":
            break  # what follows is passed on, not options of this command
        if (
            a.startswith("-")
            and a not in {"-", "--"}
            and not PLACEHOLDER.search(a)
            and not flag_ok(a, flags)
        ):
            bad.append(a)
    sub = " ".join((prog, *path))
    return [f"FAIL: '{sub}' has no option {b}" for b in bad]


def runner_help(sub: str, args: list[str]) -> str:
    """Runner options (--esp-device, ...) only show with a build folder: west flash -d DIR -H."""
    build = WORKSPACE / "build-hacktor"
    if "-d" in args and args.index("-d") + 1 < len(args):
        candidate = WORKSPACE / args[args.index("-d") + 1]
        build = candidate if candidate.exists() else build
    key = ("west", sub, "-H", str(build))
    if key not in _HELP:
        _HELP[key] = (
            True,
            # --no-rebuild: without it, `west flash -H` first rebuilds the build folder
            run(
                ["west", sub, "-d", str(build), "--no-rebuild", "-H"],
                cwd=WORKSPACE,
                timeout=60,
            )[1],
        )
    return _HELP[key][1]


def stop_at_wrapped(
    prog: str, path: tuple[str, ...], args: list[str], flags: set[str]
) -> list[str]:
    """For `podman run ... IMAGE cmd --x`, only the options before IMAGE are podman's."""
    if prog == "podman" and path == ("machine", "ssh"):
        # podman machine ssh [NAME] [COMMAND...]: everything after the first word runs in the VM
        rest = args[len(path) :]
        return rest[
            : next((i for i, a in enumerate(rest) if not a.startswith("-")), len(rest))
        ]
    if not (prog == "podman" and path[:1] in {("run",), ("exec",)}):
        return args
    takes_value = {"-v", "--volume", "-w", "--workdir", "--name", "--network", "--timeout", "-p", "--publish", "-e", "--env", "--entrypoint", "--memory"}  # fmt: skip
    out, skip = [], False
    for a in args[len(path) :]:
        if skip:
            skip = False
            continue
        if not a.startswith("-"):
            break  # the image: the rest is the container's command
        out.append(a)
        skip = a in takes_value
    return out


def check_python(args: list[str], cwd: Path | None) -> list[str]:
    """`python -m module -h` and `python3 -I script.py -h` must work, and know the flags used."""
    rest = [a for a in args if a not in {"-I", "-u"}]
    if rest[:1] == ["-m"] and len(rest) > 1:
        target, opts = ["-m", rest[1]], rest[2:]
    elif rest and rest[0].endswith(".py"):
        script = expand(rest[0], cwd)
        if script is None:
            return ["WARN: script folder unknown, not checked"]
        if not script.exists():
            return [f"FAIL: {script} not found"]
        target, opts = ["-I", str(script)], rest[1:]
    else:
        return []
    code, out = run(
        ["python3" if target[0] == "-I" else "python", *target, "-h"],
        cwd=cwd,
        timeout=30,
    )
    if code != 0:
        return [f"FAIL: '{' '.join(target)} -h' failed: {out.strip()[:200]}"]
    # argparse subcommands ("{index,search,toc}"): the flags belong to the subcommand's own -h.
    subs = re.search(
        r"\{([\w,-]+)\} \.\.\.", out
    )  # "{a,b} ...", not an option's choices
    first = next((o for o in opts if not o.startswith("-")), None)
    if subs and first:
        if first not in subs.group(1).split(","):
            return [f"FAIL: no subcommand {first}"]
        exe = "python3" if target[0] == "-I" else "python"
        code, out = run([exe, *target, first, "-h"], cwd=cwd, timeout=30)
        if code != 0:
            return [
                f"FAIL: '{' '.join(target)} {first} -h' failed: {out.strip()[:200]}"
            ]
    flags = known_flags(out)
    opts = opts[: opts.index("--")] if "--" in opts else opts
    return [
        f"FAIL: no option {o}"
        for o in opts
        if o.startswith("-") and not flag_ok(o, flags)
    ]


def check_paths(prog: str, args: list[str], cwd: Path | None) -> list[str]:
    if prog in CREATES or prog in {"git", "west", "uv", "gh", "podman", "esptool"}:
        return []  # these create, download or take container paths: too many false alarms
    # section.py FILE QUERY: the query ("15/f") is a heading, not a path
    script = next((i for i, a in enumerate(args) if a.endswith("section.py")), None)
    if script is not None:
        args = args[: script + 2]
    # sed SCRIPT FILE...: the script ("s/a/b/") is not a path
    if prog == "sed":
        first = next((i for i, a in enumerate(args) if not a.startswith("-")), None)
        if first is not None:
            args = args[:first] + args[first + 1 :]
    # logrun.py LABEL -- COMMAND, emu.py ... -- ESP-EMU ARGS: what follows -- is another program's
    if prog.startswith("python") and "--" in args:
        args = args[: args.index("--")]
    out = []
    for a in args:
        if (
            a.startswith("-")
            or "://" in a
            or PLACEHOLDER.search(a)
            or a.startswith("/dev/")
        ):
            continue
        if a.startswith(RUNTIME):
            continue  # created by the first run, not by the setup
        if a.startswith(("~", "$HOME", "/Users")) or ("/" in a and cwd):
            p = expand(a, cwd)
            if p and not p.exists() and not any(ch in a for ch in "*?[{"):
                out.append(f"WARN: path {p} doesn't exist")
    return out


def check_links(rep: Report) -> None:
    link = re.compile(r"\]\(([^)\s]+)\)")
    for doc in DOCS:
        if not doc.exists():
            continue
        for n, line in enumerate(doc.read_text(encoding="utf-8").splitlines(), 1):
            for target in link.findall(line):
                if re.match(r"^[a-z]+:|^#", target):
                    continue
                path = re.sub(r"[#:].*$", "", target)
                if path and not (doc.parent / path).exists():
                    rep.add(
                        "1",
                        "FAIL",
                        f"{doc.relative_to(ROOT)}:{n}",
                        f"link {target}",
                        "target doesn't exist",
                    )


# ---------------------------------------------------------------- level 2
def check_outputs(cmds: list[Cmd], rep: Report) -> None:
    for c in cmds:
        if not c.expect:
            continue
        if any(h in c.expect for h in HISTORY):
            rep.add("2", "SKIP", c.where, c.text, "marked as history")
            continue
        if c.text.startswith("podman") and not vm_running():
            rep.add(
                "2",
                "SKIP",
                c.where,
                c.text,
                "the Podman VM is stopped: podman machine start",
            )
            continue
        if not any(re.fullmatch(s, c.text) for s in SAFE) or PLACEHOLDER.search(c.text):
            rep.add("2", "SKIP", c.where, c.text, "not on the read-only list, not run")
            continue
        _, out = run(c.text, cwd=c.cwd or WORKSPACE, shell=True)
        ok, why = matches(c.expect, out)
        if ok:
            rep.add("2", "PASS", c.where, c.text)
        else:
            rep.add(
                "2",
                "FAIL",
                c.where,
                c.text,
                f"docs say: {c.expect}\n{why}\ngot: {out.strip()[:300]}",
            )


def matches(expect: str, out: str) -> tuple[bool, str]:
    if expect.startswith('"'):
        want = expect[1 : expect.find('"', 1)]
        return want in out, f"expected the text: {want}"
    want = re.split(r"\s+\(", expect, maxsplit=1)[0].strip()
    if want.lower().startswith("empty"):
        return out.strip() == "", "expected no output"
    words = set(out.replace(",", " ").split())
    missing = [
        w for part in re.split(r" / |, ", want) for w in part.split()
        if w not in {"…", "...", "=", "→"} and w not in words and w not in out
    ]  # fmt: skip
    return not missing, f"missing: {' '.join(missing)}"


# ---------------------------------------------------------------- podman helpers
def vm_running() -> bool:
    if sys.platform != "darwin":
        return True
    _, out = run(["podman", "machine", "inspect", "--format", "{{.State}}"])
    return out.strip() == "running"


def padded_image(build: Path, size: int) -> Path:
    data = (build / "zephyr" / "zephyr.bin").read_bytes()
    out = Path(tempfile.mkdtemp(prefix="check-emu-", dir=scratch())) / "flash.bin"
    out.write_bytes(data + b"\xff" * (size - len(data)))
    return out


def solution_build() -> Path | None:
    for name in ("build-hacktor", "build-hacktor-sdk101"):
        cfg = WORKSPACE / name / "zephyr" / ".config"
        if (
            cfg.exists()
            and "CONFIG_HACKTOR_STEP=11" in cfg.read_text()
            and (cfg.parent / "zephyr.bin").exists()
        ):
            return WORKSPACE / name
    return None


# ---------------------------------------------------------------- level 4: the shell
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
PROMPT = "hacktor:~$ "
SHELL_ERRORS = ("command not found", "wrong parameter count", "Bad parameter", "Unknown command", "Invalid argument")  # fmt: skip
# Where the docs list commands typed on the watch (the line or section they're in).
SHELL_SOURCES = [
    ("README.md", r"^On the watch console:"),
    ("setup-log.md", r"^# You should see the shell prompt"),
    ("setup-log.md", r"^\| `"),  # tables; only rows inside §15 d) are used, see below
    ("SKILL.md", r"\*\*Shell \(workshop firmware\):\*\*"),
]
# Commands the emulator can't run properly however the docs write them.
EMU_LIMITS = {
    "buzz": "the DRV2605 driver waits at boot for a bit the real chip clears by itself; "
    "a fake register chip can't, so init fails with -116 (ETIMEDOUT) and buzz with -19",
}
# Fake chips at the addresses in app.overlay, each answering the ID its Zephyr driver checks
# at boot: CST816S touch (reg 0xA7 = 0xB4), MAX17048 gauge (16-bit VERSION 0x0012),
# DRV2605 haptics (STATUS bits 7:5 = 3), LSM6DSL IMU (WHO_AM_I 0x0F = 0x6A).
FAKE_I2C = [
    "1:0x15,reg=0xa7=0xb4",
    "1:0x36,reg=0x08=0x00,reg=0x09=0x12",
    "1:0x5a,reg=0x00=0x60",
    "1:0x6a,reg=0x0f=0x6a",
]


def shell_commands() -> list[tuple[str, str, str]]:
    """(where, command, the doc line) for every watch-shell command the docs mention."""
    out = []
    for doc in DOCS:
        lines = doc.read_text(encoding="utf-8").splitlines()
        in_15d = False
        for n, line in enumerate(lines, 1):
            if line.startswith("### d) Ask the firmware"):
                in_15d = True
            elif line.startswith("###") or line.startswith("## "):
                in_15d = False
            for name, pat in SHELL_SOURCES:
                if doc.name != name or not re.search(pat, line):
                    continue
                if pat == r"^\| `" and not in_15d:
                    continue
                cell = line.split("|")[1] if line.startswith("|") else line
                for span in re.findall(r"`([^`]+)`", cell):
                    out.append((f"{doc.relative_to(ROOT)}:{n}", span, line))
    return out


def concrete(cmd: str) -> str:
    """Fill the docs' placeholders with real values: buzz [1..123] -> buzz 1."""
    cmd = re.sub(r"\[(\d+)\.\.\d+\]", r"\1", cmd)
    cmd = cmd.replace("<text>", "test").replace("<pin>", "21").replace("<effect>", "1")
    return re.sub(r"\[[^\]]*\]", "", cmd).strip()


class Emu:
    """esp-emu in a container, its console on a pipe."""

    def __init__(
        self, image: Path, extra: list[str], name: str, ports: list[str] | None = None
    ):
        cmd = [
            "podman",
            "run",
            "--rm",
            "-i",
            "--init",
            "--name",
            name,
            "--timeout",
            "900",
        ]
        for p in ports or []:
            cmd += ["-p", p]
        cmd += [
            "-v", f"{EMU_DIR}:/emu:ro", "-v", f"{image.parent}:/fw",
            EMU_IMAGE, "/emu/esp-emu", "--chip", "esp32s3", "--firmware", f"/fw/{image.name}", *extra,
        ]  # fmt: skip
        self.name = name
        self.proc = subprocess.Popen(
            cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT
        )
        self.buf = ""
        self.lock = threading.Lock()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        stdout = self.proc.stdout
        assert stdout is not None
        for chunk in iter(lambda: os.read(stdout.fileno(), 4096), b""):
            with self.lock:
                self.buf += ANSI.sub("", chunk.decode(errors="replace"))

    def wait_for(self, text: str, start: int, timeout: float) -> int | None:
        end = time.time() + timeout
        while time.time() < end:
            with self.lock:
                i = self.buf.find(text, start)
            if i >= 0:
                return i
            if self.proc.poll() is not None:
                return None
            time.sleep(0.2)
        return None

    def send(self, line: str):
        assert self.proc.stdin
        self.proc.stdin.write(line.encode() + b"\r")
        self.proc.stdin.flush()

    def stop(self):
        subprocess.run(
            ["podman", "stop", "-t", "2", self.name], capture_output=True, check=False
        )
        with contextlib.suppress(Exception):
            self.proc.wait(timeout=20)


def check_shell(rep: Report, build: Path) -> None:
    cmds = shell_commands()
    image = padded_image(build, 2 * 1024 * 1024)
    extra = ["--console", "auto", "--net", "user,net=10.0.2.0/24"]
    for dev in FAKE_I2C:
        extra += ["--i2c-dev", dev]
    emu = Emu(image, extra, "hacktor-check-emu")
    try:
        if emu.wait_for(PROMPT, 0, 180) is None:
            rep.add(
                "4",
                "FAIL",
                "emulator",
                f"boot of {build.name}",
                "no shell prompt after 180 s:\n" + emu.buf[-600:],
            )
            return
        time.sleep(3)  # let the boot messages settle
        emu.send("help")
        pos = len(emu.buf)
        end = emu.wait_for(PROMPT, pos, 20)
        roots = set(re.findall(r"^\s{2}(\S+)\s*:", emu.buf[pos:end], re.M))
        done = set()
        for where, span, line in cmds:
            cmd = concrete(span)
            if cmd.split()[0] not in roots or cmd in done:
                continue
            done.add(cmd)
            with emu.lock:
                pos = len(emu.buf)
            emu.send(cmd)
            slow = cmd.startswith(("wifi scan", "net"))
            end = emu.wait_for(
                PROMPT, emu.wait_for(cmd, pos, 10) or pos, 40 if slow else 15
            )
            reply = (
                emu.buf[pos:end].replace(cmd, "", 1).strip() if end else emu.buf[pos:]
            )
            status, why = judge(cmd, reply, line, end is not None)
            rep.add(
                "4",
                status,
                where,
                f"shell: {cmd}",
                (why + "\n" + reply[:400]).strip(),
            )
    finally:
        emu.stop()


def judge(cmd: str, reply: str, line: str, prompt_back: bool) -> tuple[str, str]:
    if not prompt_back:
        return "FAIL", "no prompt came back (hung or crashed)"
    for e in SHELL_ERRORS:
        if e in reply:
            return "FAIL", f"the shell said: {e}"
    if "Subcommands:" in reply and cmd != "help" and not cmd.endswith(("-h", "--help")):
        # Zephyr prints the parent's help when a subcommand doesn't exist
        return (
            "FAIL",
            "not a command in this firmware: the shell printed a help list instead",
        )
    for start, reason in EMU_LIMITS.items():
        if cmd.startswith(start):
            return "WARN", f"emulator limit, not a doc problem: {reason}"
    if cmd.startswith("i2c scan"):
        want = sorted(set(re.findall(r"0x([0-9a-f]{2})", line)))
        missing = [a for a in want if not re.search(rf"\b{a}\b", reply)]
        return ("FAIL", f"addresses not found: {missing}") if missing else ("PASS", "")
    should = re.search(r"should be `([^`]+)`", line)
    if should and should.group(1) not in reply:
        return "FAIL", f"docs say it should show {should.group(1)}"
    if re.search(r"\b(error|failed|fail)\b", reply, re.I):
        return (
            "WARN",
            "ran, but printed an error (may be the emulator: no real chip behind it)",
        )
    return "PASS", ""


# ---------------------------------------------------------------- level 4: esptool / west flash
def flash_commands(cmds: list[Cmd]) -> list[Cmd]:
    out = []
    for c in cmds:
        t = c.text
        if re.search(r"(^|&& )esptool (--port|-p) ", t) or re.search(
            r"(^|&& )west flash .*--esp-device", t
        ):
            out.append(c)
    return out


def check_download_mode(cmds: list[Cmd], rep: Report, build: Path) -> None:
    sock = "socket://127.0.0.1:5555"
    for c in flash_commands(cmds):
        image = padded_image(build, 8 * 1024 * 1024)  # 8 MB, like the watch's flash
        emu = Emu(image, ["--strap-mode", "0x04", "--uart-tcp", "0.0.0.0:5555"], "hacktor-check-dl", ["127.0.0.1:5555:5555"])  # fmt: skip
        try:
            if not wait_port(5555, 60):
                rep.add(
                    "4",
                    "FAIL",
                    c.where,
                    c.text,
                    "emulator's download port didn't open:\n" + emu.buf[-400:],
                )
                continue
            text = c.text.replace("$PORT", sock)
            text = re.sub(r"/dev/cu\.usbmodem\w+", sock, text)
            text = re.sub(
                r"(read-flash \S+ \S+ )\S+", rf"\g<1>{image.parent}/readback.bin", text
            )
            code, out = run(
                text, cwd=c.cwd or WORKSPACE, shell=True, timeout=600,
                extra_env={"ESPTOOL_USB_VID_PID": "303a:1001"},
            )  # fmt: skip
            status = "PASS" if code == 0 else "FAIL"
            rep.add(
                "4",
                status,
                c.where,
                c.text,
                f"ran as: {text}\n" + "\n".join(out.strip().splitlines()[-6:]),
            )
        finally:
            emu.stop()
            time.sleep(2)


def wait_port(port: int, timeout: float) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        with (
            contextlib.suppress(OSError),
            socket.create_connection(("127.0.0.1", port), timeout=2),
        ):
            return True
        time.sleep(1)
    return False


# ---------------------------------------------------------------- level 3: fresh install
FRESH_IMAGE = "localhost/hacktor-fresh-check:ubuntu-24.04"
FRESH_CONTAINERFILE = """FROM docker.io/library/ubuntu:24.04
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /usr/local/bin/
"""
# The Linux equivalents of the Mac-only lines. Everything else runs as the docs write it.
APT = (
    "apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends "
    "git cmake ninja-build gperf ccache device-tree-compiler wget xz-utils file libmagic1 ca-certificates make"
)


def fresh_script(cmds: list[Cmd]) -> tuple[str, list[str]]:
    log = SKILL / "references" / "setup-log.md"
    text = log.read_text(encoding="utf-8")
    recap = re.search(r"the whole setup as one block.*?```bash\n(.*?)```", text, re.S)
    sec5 = re.search(
        r"### Workaround: use the compiler.*?```bash\n(.*?)```", text, re.S
    )
    if not recap or not sec5:
        raise SystemExit(
            "error: couldn't find the §16 recap or the §5 workaround block in setup-log.md"
        )
    start = text[: recap.start(1)].count("\n") + 1
    lines = [
        f"echo '### setup-log.md:{start + i}: ' {shlex.quote(line)}\n{line}"
        for i, line in enumerate(recap.group(1).splitlines())
        if line.strip()
    ]
    notes = []
    script = []
    for item in lines:
        head, code = item.split("\n", 1)
        if code.startswith("brew install"):
            script += [head, APT]
            notes.append(
                "brew install → apt-get install (Linux names of the same tools)"
            )
        elif code.startswith("# §5"):
            s5 = sec5.group(1)
            s5 = s5.replace("macos-x86_64", "linux-x86_64").replace(
                "shasum -a 256 -c -", "sha256sum -c -"
            )
            s5 = re.sub(
                r"gh release download (\S+) -R (\S+) \\\n\s*-p '([^']+)' -p '([^']+)'",
                r"wget -q https://github.com/\2/releases/download/\1/\3 https://github.com/\2/releases/download/\1/\4",
                s5,
            )
            script += [head, s5]
            notes.append(
                "§5: macos-x86_64 → linux-x86_64, gh release download → wget, shasum → sha256sum"
            )
        elif code.startswith("# §7"):
            script += [head, "cp /mnt/env.sh ~/zephyrproject/env.sh"]
            notes.append("§7: copies the real ~/zephyrproject/env.sh from the Mac")
        elif code.lstrip().startswith("#"):
            continue
        else:
            script += [head, code]
    body = (
        "set -euo pipefail\ncd ~\n"
        + "\n".join(script)
        + "\necho '### DONE'\nls -la ~/zephyrproject/build-hacktor/zephyr/zephyr.bin\n"
    )
    return body, notes


def check_fresh(cmds: list[Cmd], rep: Report) -> None:
    script, notes = fresh_script(cmds)
    tmp = Path(tempfile.mkdtemp(prefix="check-fresh-", dir=scratch()))
    (tmp / "Containerfile").write_text(FRESH_CONTAINERFILE)
    (tmp / "fresh.sh").write_text(script)
    code, out = run(
        [
            "podman",
            "build",
            "-q",
            "-t",
            FRESH_IMAGE.removeprefix("localhost/"),
            str(tmp),
        ],
        timeout=900,
    )
    if code:
        rep.add("3", "FAIL", "fresh install", "building the test image", out[-500:])
        return
    print(
        "level 3: replaying setup-log §16 in a fresh Ubuntu container (~15 min)...",
        file=sys.stderr,
    )
    log = tmp / "fresh.log"
    with log.open("w") as f:
        code = subprocess.run(
            ["podman", "run", "--rm", "--name", "hacktor-check-fresh", "--timeout", "7200",
             "-v", f"{ENV_SH}:/mnt/env.sh:ro", "-v", f"{tmp}:/check:ro",
             FRESH_IMAGE, "bash", "/check/fresh.sh"],
            stdout=f, stderr=subprocess.STDOUT, check=False,
        ).returncode  # fmt: skip
    out = log.read_text(errors="replace")
    steps = re.findall(r"^### (setup-log\.md:\d+): (.*)$", out, re.M)
    for n, (where, cmd) in enumerate(steps):
        last = n == len(steps) - 1
        if last and code != 0:
            rep.add(
                "3",
                "FAIL",
                where,
                cmd,
                f"stopped here (exit {code}); log: {log}\n" + out[-800:],
            )
        else:
            rep.add("3", "PASS", where, cmd)
    if code == 0 and "### DONE" in out:
        rep.add(
            "3",
            "PASS",
            "fresh install",
            "whole recap, ending with a built zephyr.bin",
            "; ".join(notes),
        )
    elif not steps:
        rep.add("3", "FAIL", "fresh install", "container run", out[-800:])
    print(f"level 3 log: {log}", file=sys.stderr)


# ---------------------------------------------------------------- main
def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument(
        "--levels", default="1,2", help="comma list of 1,2,3,4, or 'all' (default 1,2)"
    )
    p.add_argument("-v", "--verbose", action="store_true", help="also list what passed")
    args = p.parse_args()
    levels = (
        {"1", "2", "3", "4"} if args.levels == "all" else set(args.levels.split(","))
    )

    rep = Report()
    cmds = read_commands()
    print(f"{len(cmds)} command lines in {len(DOCS)} files", file=sys.stderr)
    if "1" in levels:
        check_static(cmds, rep)
        check_links(rep)
    if "2" in levels:
        check_outputs(cmds, rep)
    if levels & {"3", "4"} and not vm_running():
        sys.exit("error: levels 3 and 4 need the Podman VM: podman machine start")
    if "4" in levels:
        build = solution_build()
        if build is None:
            rep.add("4", "FAIL", "emulator", "needs a build of the solution code (CONFIG_HACKTOR_STEP=11)",
                    "build-hacktor or build-hacktor-sdk101, from the solution tag")  # fmt: skip
        else:
            print(
                f"level 4: shell commands in esp-emu ({build.name})...", file=sys.stderr
            )
            check_shell(rep, build)
            print("level 4: esptool / west flash in download mode...", file=sys.stderr)
            check_download_mode(cmds, rep, build)
    if "3" in levels:
        check_fresh(cmds, rep)
    for c in cmds:  # what no level can run
        if re.search(
            r"/dev/cu\.|miniterm|system_profiler", c.text
        ) and not flash_commands([c]):
            rep.add("-", "MANUAL", c.where, c.text, "needs the real watch on USB")
    code = rep.show(args.verbose)
    # Delete the emulator's flash images; keep only a level 3 log, if there is one.
    for tmp in _SCRATCH:
        for path in tmp.iterdir():
            if path.name.startswith("check-fresh-"):
                for f in path.iterdir():
                    if f.name != "fresh.log":
                        f.unlink()
            else:
                shutil.rmtree(path, ignore_errors=True)
        if not any(tmp.iterdir()):
            tmp.rmdir()
    sys.exit(code)


if __name__ == "__main__":
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    main()
