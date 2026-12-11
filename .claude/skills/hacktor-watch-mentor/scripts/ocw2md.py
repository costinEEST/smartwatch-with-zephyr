#!/usr/bin/env python3
"""Convert a saved ocw.cs.pub.ro page (DokuWiki, saved with the SingleFile
browser extension or "Save Page As") into a light Markdown file for AI reading.

Why: the saved .html keeps everything (images inlined as base64), so it is
2+ MB and expensive for an LLM to read. The .md next to it is only the text,
headings, code blocks, tables and links.

Images: SingleFile stores each picture inside the .html as a base64 data: URI.
They are decoded into a folder next to the page (01.html -> 01.assets/) and
embedded in the .md as ![alt](01.assets/name.png), so GitHub shows them. Each
image keeps a link to its page on ocw.cs.pub.ro. An image that SingleFile did
not capture (it hadn't loaded, or failed to load) is linked online and reported
as "remote image". Save such a picture by hand as NN.assets/manual/<its file
name> (the name at the end of the reported URL) and convert again to embed it.

Usage (stdlib only, no installs), from the skill folder:
    python3 -I scripts/ocw2md.py --sync                    # convert every new/changed .html under
                                                           # references/ocw/ and list pages still missing
    python3 -I scripts/ocw2md.py path/to/page.html         # convert one page -> path/to/page.md
    python3 -I scripts/ocw2md.py --sidebar path/to/page.html  # print the sidebar links by section
"""

import base64
import hashlib
import re
import sys
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path


@dataclass
class ListLevel:
    """One open <ul>/<ol> and how many <li> it has had so far."""

    tag: str
    count: int = 0


IMAGE_TYPES = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/gif": ".gif",
    "image/webp": ".webp",
    "image/svg+xml": ".svg",
}
OCW_BASE = "https://ocw.cs.pub.ro"

BLOCK_HEADINGS = {"h1": "#", "h2": "##", "h3": "###", "h4": "####", "h5": "#####"}


class OcwParser(HTMLParser):
    """Collects the main article (div.left_page) as Markdown and the
    right sidebar's links grouped by their <h1> section."""

    def __init__(self, assets: Path | None = None):
        super().__init__(convert_charrefs=True)
        self.out = []  # Markdown chunks for the article
        self.assets = assets  # where to write images (None: don't write files)
        self.images: dict[
            str, str
        ] = {}  # content hash -> file name, to reuse duplicates
        self.remote_images: list[str] = []  # images SingleFile didn't embed
        self.zone = None  # "page" | "sidebar" | None
        self.zone_depth = 0  # <div> nesting depth inside the current zone
        self.pre = 0  # inside <pre>: keep whitespace
        self.href = None  # current link target
        self.link_text = ""
        self.list_stack: list[ListLevel] = []  # open lists, for markers and indentation
        self.row = None  # current table row cells
        self.cell = None
        self.table_rows = 0
        self.sidebar = {}  # section -> [(title, url)]
        self.sidebar_section = None
        self.heading = None  # sidebar heading text being captured
        self.skip = 0  # inside <script>/<style>/edit buttons

    # -- helpers ---------------------------------------------------------
    def image(self, a) -> str:
        """Markdown for one <img>: decode an inlined data: URI to a file in
        self.assets, or fall back to the online address."""
        # Brackets in alt text (e.g. licence credits) would end the Markdown link early.
        alt = (
            " ".join((a.get("alt") or a.get("title") or "").split())
            .replace("[", "(")
            .replace("]", ")")
        )
        src = a.get("src") or ""
        m = re.match(r"data:([\w/+.-]+);base64,(.*)", src, re.S)
        if m and m.group(1) in IMAGE_TYPES:
            data = base64.b64decode(m.group(2))
            if len(data) < 200:
                return ""  # 1x1 placeholders and spacer pixels
            if self.assets is None:
                return f"![{alt}](image)"
            digest = hashlib.sha256(data).hexdigest()[:8]
            name = self.images.get(digest)
            if name is None:
                ext = IMAGE_TYPES[m.group(1)]
                # Name it after the alt text, else after the file the wrapping link points to
                # (DokuWiki links each picture to .../_detail/<path>/<file>?id=...).
                hint = alt or Path((self.href or "").split("?")[0]).name
                stem = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(hint).stem)[:60].strip(
                    "._"
                )
                name = f"{stem or 'image'}{ext}"
                if name in self.images.values():
                    name = f"{stem or 'image'}-{digest}{ext}"
                self.images[digest] = name
                self.assets.mkdir(exist_ok=True)
                (self.assets / name).write_bytes(data)
            return f"![{alt}]({self.assets.name}/{name})"
        # Not captured: a picture that hadn't loaded or failed to load, which SingleFile replaces
        # by an empty SVG placeholder,
        # or a plain URL. ocw.cs.pub.ro blocks bots, so GitHub couldn't show the online image
        # either: write a text link instead of a broken picture, and report it.
        url = src if src and not src.startswith("data:") else ""
        if not url and self.href and "/_detail/" in self.href:
            url = self.href.split("?")[0].replace(
                "/_detail/", "/_media/"
            )  # the full-size file
        if url.startswith("/"):
            url = OCW_BASE + url
        if not url:
            return ""
        # A copy saved by hand (right-click > Save Image As) under NN.assets/manual/<file name>
        # is used instead. That subfolder is never emptied by a rebuild.
        if self.assets is not None:
            manual = self.assets / "manual" / Path(url).name
            if manual.is_file():
                return f"![{alt}]({self.assets.name}/manual/{manual.name})"
        self.remote_images.append(url)
        label = f"image not saved: {alt or Path(url).name} (online)"
        if self.href:
            self.href = url  # the wrapping link would only repeat the image page
            return label
        return f"[{label}]({url})"

    def flush_cell(self):
        if self.cell is not None:
            cell = " ".join("".join(self.cell).split()).replace("|", "\\|")
            self.cell = None
            if self.row is not None:
                self.row.append(cell)

    def flush_row(self):
        self.flush_cell()
        if self.row:
            self.out.append("| " + " | ".join(self.row) + " |\n")
            if self.table_rows == 0:
                self.out.append("|" + "---|" * len(self.row) + "\n")
            self.table_rows += 1
        self.row = None

    def emit(self, text):
        if self.cell is not None:
            self.cell.append(text)
        else:
            self.out.append(text)

    # -- parser callbacks -----------------------------------------------
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = a.get("class") or ""
        if tag == "div":
            if self.zone:
                self.zone_depth += 1
            elif "left_page" in cls.split():
                self.zone, self.zone_depth = "page", 1
                return
            elif "right_sidebar" in cls.split():
                self.zone, self.zone_depth = "sidebar", 1
                return
        if tag in ("script", "style") or (tag == "form" and self.zone == "page"):
            self.skip += 1
        if self.skip or not self.zone:
            return

        if self.zone == "sidebar":
            if tag == "h1":
                self.heading = ""
            elif (
                tag == "a"
                and self.sidebar_section
                and a.get("href", "").startswith("http")
            ):
                self.href, self.link_text = a["href"], ""
            return

        # zone == "page"
        if tag in BLOCK_HEADINGS:
            self.emit("\n\n" + BLOCK_HEADINGS[tag] + " ")
        elif tag == "p":
            self.emit("\n\n")
        elif tag == "br":
            self.emit("\n")
        elif tag == "pre":
            self.pre += 1
            lang = next(
                (c.split("-", 1)[1] for c in cls.split() if c.startswith("language-")),
                "",
            )
            if not lang:
                lang = next(
                    (
                        c
                        for c in cls.split()
                        if c
                        in (
                            "c",
                            "bash",
                            "sh",
                            "dts",
                            "cmake",
                            "python",
                            "kconfig",
                            "yaml",
                            "text",
                        )
                    ),
                    "",
                )
            self.emit("\n\n```" + lang + "\n")
        elif tag == "code" and not self.pre:
            self.emit("`")
        elif tag in ("strong", "b"):
            self.emit("**")
        elif tag in ("em", "i"):
            self.emit("_")
        elif tag in ("ul", "ol"):
            self.list_stack.append(ListLevel(tag))
        elif tag == "li":
            depth = max(len(self.list_stack) - 1, 0)
            level = self.list_stack[-1] if self.list_stack else ListLevel("ul")
            level.count += 1
            marker = f"{level.count}." if level.tag == "ol" else "-"
            self.emit("\n" + "  " * depth + marker + " ")
        elif tag == "a":
            href = a.get("href", "")
            if href and not href.startswith("#") and "do=" not in href:
                self.href, self.link_text = href, ""
        elif tag == "img":
            md = self.image(a)
            if md and self.href:
                self.link_text += md  # the link wraps the image: [![alt](file)](url)
            elif md:
                self.emit(md)
        elif tag == "table":
            self.table_rows = 0
            self.emit("\n\n")
        elif tag == "tr":
            self.flush_row()  # SingleFile omits optional </td></tr> tags
            self.row = []
        elif tag in ("td", "th"):
            self.flush_cell()
            self.cell = []

    def handle_endtag(self, tag):
        if tag == "div" and self.zone:
            self.zone_depth -= 1
            if self.zone_depth == 0:
                self.zone = None
            return
        if tag in ("script", "style") or (
            tag == "form" and self.zone == "page" and self.skip
        ):
            self.skip = max(self.skip - 1, 0)
            return
        if self.skip or not self.zone:
            return

        if self.zone == "sidebar":
            if tag == "h1" and self.heading is not None:
                self.sidebar_section = " ".join(self.heading.split())
                self.sidebar.setdefault(self.sidebar_section, [])
                self.heading = None
            elif tag == "a" and self.href:
                title = " ".join(self.link_text.split())
                self.sidebar[self.sidebar_section].append((title, self.href))
                self.href = None
            return

        if tag == "pre":
            self.pre -= 1
            self.emit("\n```\n")
        elif tag == "code" and not self.pre:
            self.emit("`")
        elif tag in ("strong", "b"):
            self.emit("**")
        elif tag in ("em", "i"):
            self.emit("_")
        elif tag in ("ul", "ol"):
            if self.list_stack:
                self.list_stack.pop()
            if not self.list_stack:
                self.emit("\n")
        elif tag == "a" and self.href:
            text = " ".join(self.link_text.split())
            self.emit(
                f"[{text}]({self.href})"
                if text and text != self.href
                else f"<{self.href}>"
            )
            self.href = None
        elif tag in ("td", "th"):
            self.flush_cell()
        elif tag in ("tr", "table"):
            self.flush_row()

    def handle_data(self, data):
        if self.skip or not self.zone:
            return
        if self.zone == "sidebar":
            if self.heading is not None:
                self.heading += data
            elif self.href:
                self.link_text += data
            return
        if self.href:
            self.link_text += data
            return
        if self.pre:
            self.emit(data)
        else:
            self.emit(re.sub(r"\s+", " ", data))


def parse(path, assets: Path | None = None):
    src = Path(path).read_text(encoding="utf-8")
    p = OcwParser(assets)
    p.feed(src)
    url = re.search(r"url:\s*(\S+)", src[:2000])
    saved = re.search(r"saved date:\s*([^\n]+)", src[:2000])
    title = re.search(r"<title>\s*(.*?)\s*</title>", src, re.S)
    return (
        p,
        (url.group(1) if url else "?"),
        (saved.group(1).strip() if saved else "?"),
        (title.group(1) if title else ""),
    )


def to_markdown(path):
    assets = Path(path).with_suffix(".assets")
    if assets.is_dir():  # rebuild from scratch so removed images don't linger
        for old in assets.iterdir():
            if old.is_file():  # keep manual/ (pictures saved by hand)
                old.unlink()
    p, url, saved, title = parse(path, assets)
    body = "".join(p.out)
    # Trim stray indentation outside code fences.
    lines, in_code = [], False
    for line in body.split("\n"):
        if line.startswith("```"):
            in_code = not in_code
        lines.append(
            line
            if in_code
            else (
                line.lstrip()
                if not line.lstrip().startswith(
                    ("-", "1", "2", "3", "4", "5", "6", "7", "8", "9")
                )
                else line.rstrip()
            )
        )
    body = "\n".join(lines)
    body = re.sub(r"[ \t]+\n", "\n", body)
    body = re.sub(r"\n{3,}", "\n\n", body).strip()
    header = (
        f"<!-- Generated by scripts/ocw2md.py from {Path(path).name}. Do not edit by hand. -->\n"
        f"<!-- Online: {url} | Saved: {saved} -->\n\n"
    )
    out = Path(path).with_suffix(".md")
    out.write_text(header + body + "\n", encoding="utf-8")
    images = f", {len(p.images)} images in {assets.name}/" if p.images else ""
    print(f"wrote {out} ({out.stat().st_size // 1024} KB{images}) from {title.strip()}")
    for remote in dict.fromkeys(p.remote_images):  # each missing image once
        print(f"  remote image (not in the saved page): {remote}")


def print_sidebar(path):
    p, *_ = parse(path)
    for section, links in p.sidebar.items():
        print(f"## {section}")
        for title, href in links:
            print(f"- {title} | {href}")


OCW_DIR = Path(__file__).resolve().parent.parent / "references" / "ocw"
ROW = re.compile(
    r"^\|\s*(?P<title>[^|]+?)\s*\|\s*<?(?P<url>https://ocw\.cs\.pub\.ro/courses/[^|>\s]+)>?\s*\|\s*`(?P<local>[^`]+)`"
)


def sync():
    """Convert saved pages whose .md is missing or older, then compare with INDEX.md."""
    for html in sorted(OCW_DIR.rglob("*.html")):
        md = html.with_suffix(".md")
        if not md.exists() or md.stat().st_mtime < html.stat().st_mtime:
            to_markdown(html)
    saved, missing = [], []
    for line in (OCW_DIR / "INDEX.md").read_text(encoding="utf-8").splitlines():
        m = ROW.match(line)
        if m:
            (saved if (OCW_DIR / m["local"]).exists() else missing).append(m)
    print(f"\nSaved: {len(saved)}   Missing: {len(missing)}")
    for m in missing:
        print(f"  missing  {m['local']:<34} <- {m['url']}")


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args:
        sys.exit(__doc__)
    if args[0] in {"-h", "--help"}:
        print(__doc__)
        sys.exit(0)
    if args[0] == "--sidebar":
        print_sidebar(args[1])
    elif args[0] == "--sync":
        sync()
    else:
        for f in args:
            if not f.endswith(".html"):
                sys.exit(f"error: expected a saved .html page, got {f}")
            to_markdown(f)
