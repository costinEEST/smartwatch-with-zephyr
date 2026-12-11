#!/usr/bin/env python3
"""Print one section of a Markdown file, or list its sections with sizes.

Why: the long references (setup-log.md is ~10,000 words, the workshop guide ~6,600)
cost thousands of tokens to read whole, and most questions need one section. Find
the section, print only it. Headings inside ``` code blocks are ignored.

Usage (stdlib only), from the skill folder:
    python3 -I scripts/section.py references/setup-log.md            # list: line, words, heading
    python3 -I scripts/section.py references/setup-log.md 15         # "## 15. ..." up to the next ## heading
    python3 -I scripts/section.py references/setup-log.md 15/f       # sub-heading "f) ..." inside section 15
    python3 -I scripts/section.py references/ocw/si/workshops/hacktor.md "TODO 2.1"
    python3 -I scripts/section.py references/gotchas.md flashing     # case-insensitive

A query matches a heading that starts with it (then a space, "." or ")"), else one
that contains it. "A/B" looks for B only inside A. Several matches: they are listed,
pick one with a longer query.
"""

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")


@dataclass
class Section:
    level: int
    title: str
    start: int  # index of the heading line
    end: int  # index after the last line


def sections(lines: list[str]) -> list[Section]:
    found: list[Section] = []
    fence = False
    for i, line in enumerate(lines):
        if line.lstrip().startswith(("```", "~~~")):
            fence = not fence
        m = None if fence else HEADING.match(line)
        if m:
            found.append(Section(len(m.group(1)), m.group(2), i, len(lines)))
    for k, s in enumerate(found):
        for later in found[k + 1 :]:
            if later.level <= s.level:
                s.end = later.start
                break
    return found


def matches(title: str, part: str) -> int:
    """2 = starts with the query, 1 = contains it, 0 = no."""
    t, p = title.lower(), part.lower().strip()
    if re.match(re.escape(p) + r"($|[\s.):])", t):
        return 2
    return 1 if p in t else 0


def find(all_sections: list[Section], query: str) -> list[Section]:
    parts = query.split("/")
    pool = all_sections
    for n, part in enumerate(parts):
        scored = [(matches(s.title, part), s) for s in pool]
        best = max((score for score, _ in scored), default=0)
        hits = [s for score, s in scored if score == best and best > 0]
        if not hits or n == len(parts) - 1 or len(hits) > 1:
            return hits
        parent = hits[0]
        pool = [s for s in all_sections if parent.start < s.start < parent.end]
    return pool


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("file", type=Path)
    p.add_argument("query", nargs="?", help="heading to print; omit to list headings")
    a = p.parse_args()
    if not a.file.exists():
        sys.exit(f"error: {a.file} not found")
    lines = a.file.read_text().splitlines()
    found = sections(lines)
    if not a.query:
        for s in found:
            words = len(" ".join(lines[s.start : s.end]).split())
            print(
                f"{s.start + 1:5}  {words:6}w  {'  ' * (s.level - 1)}{'#' * s.level} {s.title}"
            )
        print(f"\n{len(' '.join(lines).split())} words in total", file=sys.stderr)
        return
    hits = find(found, a.query)
    if not hits:
        sys.exit(
            f"error: no heading matches {a.query!r}. List them: section.py {a.file}"
        )
    if len(hits) > 1:
        print(
            f"{len(hits)} headings match {a.query!r}; use a longer query:",
            file=sys.stderr,
        )
        for s in hits:
            print(f"  line {s.start + 1}: {'#' * s.level} {s.title}", file=sys.stderr)
        sys.exit(1)
    s = hits[0]
    print(f"<!-- {a.file} lines {s.start + 1}-{s.end} -->")
    print("\n".join(lines[s.start : s.end]).rstrip())


if __name__ == "__main__":
    main()
