#!/usr/bin/env python3
"""Build references/ocw/si/cursuri/slides/LINKS.md: for every SI course, the
slides PDF link, the YouTube recording link, and whether the PDF is saved.

Why not curl? ocw.cs.pub.ro answers automated clients (curl, wget, AI fetch
tools) with an Anubis "Access Denied" page, and that includes the PDFs under
/_media/. So pages and PDFs are saved by hand in Firefox, and this script
does the rest offline:

  1. reads every saved course page  references/ocw/si/cursuri/NN.html
  2. extracts the slides (.pdf) and YouTube links from it
  3. checks which PDFs are already in references/ocw/si/cursuri/slides/
  4. writes slides/LINKS.md and prints the PDFs still to download

Usage, from the skill folder (stdlib only):
    python3 -I scripts/cursuri_links.py
"""

import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse

SKILL = Path(__file__).resolve().parent.parent
CURSURI = SKILL / "references" / "ocw" / "si" / "cursuri"
SLIDES = CURSURI / "slides"
BASE = "https://ocw.cs.pub.ro/courses/si/cursuri/"

# Course titles from the sidebar of https://ocw.cs.pub.ro/courses/si
TITLES = {
    "01": "Intro",
    "02": "Arhitectura Embedded",
    "03": "Consumul de energie in embedded (1)",
    "04": "Consumul de energie in embedded (2)",
    "05": "Software Power Management (1)",
    "06": "Software Power Management (2)",
    "07": "Sisteme de control (1)",
    "08": "Sisteme de control cu logică fuzzy",
    "09": "Software de timp real",
    "10": "Sisteme Reconfigurabile",
    "11": "Energy Harvesting",
    "12": "Internet of Things",
}

# Links collected by hand from the live page when the course page itself isn't saved.
# A saved NN.html always wins over these.
MANUAL = {
    "01": {
        "pdfs": ["https://ocw.cs.pub.ro/courses/_media/si/cursuri/l01_2026.pdf"],
        "videos": ["https://www.youtube.com/watch?v=LoeZsrgONUY"],
    },
    "02": {
        "pdfs": ["https://ocw.cs.pub.ro/courses/_media/si/cursuri/l02_2026.pdf"],
        "videos": ["https://www.youtube.com/watch?v=RLOQxzbwnbE"],
    },
}

# Courses whose pages had no slides or recording yet, as checked by hand on the
# given date. Remove a course from here once its materials appear online.
NOT_PUBLISHED = {
    nn: "2026-12-10"
    for nn in ("03", "04", "05", "06", "07", "08", "09", "10", "11", "12")
}

YT = re.compile(
    r"(youtube(-nocookie)?\.com/(watch|embed|live|shorts)|youtu\.be/)", re.I
)


class LinkParser(HTMLParser):
    """Collect hrefs/srcs from the page body only (skip the right sidebar)."""

    def __init__(self, page_url):
        super().__init__(convert_charrefs=True)
        self.page_url = page_url
        self.depth = 0  # <div> depth inside the sidebar, 0 = not in it
        self.urls = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "div":
            if self.depth:
                self.depth += 1
            elif "right_sidebar" in (a.get("class") or "").split():
                self.depth = 1
        if self.depth:
            return
        for key in ("href", "src", "data-src"):
            if a.get(key) and not a[key].startswith("data:"):
                self.urls.append(urljoin(self.page_url, a[key]))

    def handle_endtag(self, tag):
        if tag == "div" and self.depth:
            self.depth -= 1


def normalize_pdf(url):
    """DokuWiki links PDFs as /_media/<ns>/<file>.pdf or /lib/exe/fetch.php?media=<ns>:<file>.pdf."""
    p = urlparse(url)
    m = re.search(r"media=([^&]+\.pdf)", p.query, re.I)
    if m:
        return "https://ocw.cs.pub.ro/courses/_media/" + unquote(m.group(1)).replace(
            ":", "/"
        )
    return url.split("?")[0].split("#")[0]


def normalize_video(url):
    m = re.search(r"(?:v=|youtu\.be/|embed/|live/|shorts/)([\w-]{11})", url)
    return f"https://www.youtube.com/watch?v={m.group(1)}" if m else url


def unique(seq):
    return list(dict.fromkeys(seq))


def extract(html_path, page_url):
    p = LinkParser(page_url)
    p.feed(html_path.read_text(encoding="utf-8", errors="replace"))
    pdfs = unique(normalize_pdf(u) for u in p.urls if ".pdf" in u.lower())
    videos = unique(normalize_video(u) for u in p.urls if YT.search(u))
    return pdfs, videos


def main():
    SLIDES.mkdir(parents=True, exist_ok=True)
    rows, todo = [], []
    for nn, title in TITLES.items():
        page_url = BASE + nn
        html = CURSURI / f"{nn}.html"
        if html.exists():
            pdfs, videos = extract(html, page_url)
            source = f"saved page `{nn}.html`"
        elif nn in MANUAL:
            pdfs, videos = MANUAL[nn]["pdfs"], MANUAL[nn]["videos"]
            source = "copied by hand"
        elif nn in NOT_PUBLISHED:
            pdfs, videos, source = (
                [],
                [],
                f"not published yet (checked {NOT_PUBLISHED[nn]})",
            )
        else:
            pdfs, videos, source = [], [], "**page not saved yet**"

        pdf_cells = []
        for url in pdfs:
            name = Path(urlparse(url).path).name
            if (SLIDES / name).exists():
                pdf_cells.append(f"[{name}]({name}) ✅ ([online]({url}))")
            else:
                pdf_cells.append(f"{name} ⬜ ([online]({url}))")
                todo.append((nn, url, name))
        video_cells = [f"[{v.rsplit('=', 1)[-1]}]({v})" for v in videos]
        rows.append(
            f"| {nn} | [{title}]({page_url}) | {'<br>'.join(pdf_cells) or '—'} "
            f"| {'<br>'.join(video_cells) or '—'} | {source} |"
        )

    out = SLIDES / "LINKS.md"
    out.write_text(
        "<!-- Generated by scripts/cursuri_links.py. Do not edit by hand; edit MANUAL in the script or save the page. -->\n"
        "# SI courses (cursuri): slides and recordings\n\n"
        "Slides PDFs are stored in this folder under their original file names. ✅ = saved here, ⬜ = still to download.\n"
        "Course pages: `../NN.html` (original) and `../NN.md` (text copy). Online index: https://ocw.cs.pub.ro/courses/si\n\n"
        "| # | Course (online page) | Slides (PDF) | Recording (YouTube) | Links taken from |\n"
        "|---|---|---|---|---|\n" + "\n".join(rows) + "\n\n"
        "## How to update\n\n"
        "1. Save the course page `https://ocw.cs.pub.ro/courses/si/cursuri/NN` with SingleFile as `../NN.html`.\n"
        "   When a course marked *not published yet* gets materials, remove it from `NOT_PUBLISHED` in the script (or add its links to `MANUAL`).\n"
        "2. Download each ⬜ PDF in Firefox (click its online link) and save it here under the same file name.\n"
        "3. From the skill folder, run `python3 -I scripts/cursuri_links.py` (and `python3 -I scripts/ocw2md.py --sync` for the text copies).\n",
        encoding="utf-8",
    )
    print(f"wrote {out}")
    missing_pages = [
        nn
        for nn in TITLES
        if not (CURSURI / f"{nn}.html").exists()
        and nn not in MANUAL
        and nn not in NOT_PUBLISHED
    ]
    if missing_pages:
        print(f"course pages not saved yet: {', '.join(missing_pages)}")
    if todo:
        print(
            "PDFs to download in Firefox (save into references/ocw/si/cursuri/slides/):"
        )
        for nn, url, _name in todo:
            print(f"  {nn}  {url}")


if __name__ == "__main__":
    main()
