#!/usr/bin/env python3
# /// script
# requires-python = ">=3.12"
# dependencies = ["pypdf[image]>=6"]  # [image] = Pillow, for the images command
# ///
"""Search the reference books kept in backup/ (personal copies, never committed).

`index` turns each PDF in backup/ into one text file per page, plus its table of
contents, under backup/text/<book>/ (also gitignored). After that, `search`, `toc`
and `show` work on the text, need nothing installed, and give page numbers. Read the
exact pages in the PDF afterwards to see code listings and figures as printed.

Books (slug: file):
  zephyr-cookbook  Zephyr RTOS Cookbook (Jamil, Bourjilat, Packt): Zephyr recipes
  bare-metal-c     Bare-Metal Embedded C Programming (Gbati, Packt 2024): what Zephyr hides
  arm-debugging    Practical Debugging for Embedded ARM Systems (Vidović, Packt 2026): faults, tracing
  armv8-reversing  Reverse Engineering Armv8-A Systems (Kim, Packt 2025): Arm64 kernel, firmware, TrustZone

Usage, from the skill folder:
    uv run scripts/books.py index                    # once, and after adding a PDF (needs pypdf: uv fetches it)
    python3 -I scripts/books.py search 'k_timer'     # regex, case-insensitive, every book (body pages;
                                                     # --all adds contents, preface and index)
    python3 -I scripts/books.py search 'i2c.*read' --book zephyr-cookbook -C 2
    python3 -I scripts/books.py toc --book bare-metal-c
    python3 -I scripts/books.py show zephyr-cookbook 114   # print the text of PDF page 114
    uv run scripts/books.py images zephyr-cookbook 114     # save that page's figures as image files

Page numbers: "p.93 (PDF 114)" = printed page 93, which is page 114 of the PDF file.
Use the PDF number to open the page, e.g. with a PDF viewer's "go to page".
"""

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
BACKUP = ROOT / "backup"
TEXT = BACKUP / "text"
# Part of the PDF file name -> (slug, clean title). Unknown PDFs get a slug from their file name.
BOOKS = {
    "Zephyr RTOS Cookbook": (
        "zephyr-cookbook",
        "Zephyr RTOS Cookbook (Jamil, Bourjilat, Packt)",
    ),
    "Bare-Metal Embedded C": (
        "bare-metal-c",
        "Bare-Metal Embedded C Programming (Gbati, Packt 2024)",
    ),
    "Practical Debugging for Embedded ARM": (
        "arm-debugging",
        "Practical Debugging for Embedded ARM Systems (Vidović, Packt 2026)",
    ),
    "Reverse Engineering Armv8-A": (
        "armv8-reversing",
        "Reverse Engineering Armv8-A Systems (Kim, Packt 2025)",
    ),
}
INDEX_MARK = re.compile(
    r"idx_[0-9a-f]{8}"
)  # index anchors the publisher left in the text


def slug_for(pdf: Path) -> tuple[str, str]:
    for key, (slug, title) in BOOKS.items():
        if key in pdf.name:
            return slug, title
    return re.sub(r"[^a-z0-9]+", "-", pdf.stem.lower())[:40].strip("-"), pdf.stem


# ---------------------------------------------------------------- index (needs pypdf)
def outline(reader, items, labels: list[str], depth: int = 0) -> list[dict]:
    """The PDF's bookmarks as a flat list: depth, title, PDF page, printed page."""
    entries = []
    for item in items:
        if isinstance(item, list):
            entries += outline(reader, item, labels, depth + 1)
            continue
        n = reader.get_destination_page_number(item) + 1
        title = " ".join(item.title.split())
        entries.append(
            {"depth": depth, "title": title, "pdf": n, "label": labels[n - 1]}
        )
    return entries


def guess_labels(texts: list[str], labels: list[str]) -> list[str]:
    """Some PDFs have no page labels (every label is just the PDF number). Then read the
    printed number from the running header ("3      Chapter title" / "Chapter 1      2")
    and use the most common PDF-minus-printed offset. Pages before it are "front"."""
    if any(label != str(i) for i, label in enumerate(labels, 1)):
        return labels  # real labels: keep them
    offsets: dict[int, int] = {}
    for i, text in enumerate(texts, 1):
        first = text.split("\n", 1)[0]
        m = re.match(r"\s*(\d+)\s{2,}\S", first) or re.search(
            r"\S\s{2,}(\d+)\s*$", first
        )
        if m and 0 < int(m.group(1)) < i:
            off = i - int(m.group(1))
            offsets[off] = offsets.get(off, 0) + 1
    if not offsets:
        return labels
    off, count = max(offsets.items(), key=lambda kv: kv[1])
    if count < max(10, len(texts) // 4):
        return labels  # not convincing: keep PDF numbers
    return [str(i - off) if i > off else "front" for i in range(1, len(texts) + 1)]


def merge_chapter_numbers(toc: list[dict]) -> list[dict]:
    """Bookmarks like "1" + "A Brief History..." on the same page -> "Chapter 1: A Brief History..."."""
    merged: list[dict] = []
    for entry in toc:
        prev = merged[-1] if merged else None
        if (
            prev
            and re.fullmatch(r"\d+", prev["title"])
            and prev["pdf"] == entry["pdf"]
            and prev["depth"] == entry["depth"]
        ):
            prev["title"] = f"Chapter {prev['title']}: {entry['title']}"
            continue
        merged.append(entry)
    return merged


def index(force: bool) -> None:
    try:
        import logging

        import pypdf

        logging.getLogger("pypdf").setLevel(
            logging.ERROR
        )  # hide "Limiting excessive newlines"
    except ImportError:
        sys.exit(
            "error: indexing needs pypdf. Run it with: uv run scripts/books.py index"
        )
    pdfs = sorted(BACKUP.glob("*.pdf"))
    if not pdfs:
        sys.exit(f"error: no PDF in {BACKUP}")
    summary = []
    for pdf in pdfs:
        slug, title = slug_for(pdf)
        out = TEXT / slug
        meta_path = out / "meta.json"
        stamp = {
            "file": pdf.name,
            "size": pdf.stat().st_size,
            "mtime": int(pdf.stat().st_mtime),
        }
        if not force and meta_path.exists():
            meta = json.loads(meta_path.read_text())
            if all(meta.get(k) == v for k, v in stamp.items()):
                print(f"{slug}: up to date ({meta['pages']} pages)")
                summary.append(meta)
                continue
        reader = pypdf.PdfReader(pdf)
        texts = []
        for page in reader.pages:
            try:
                text = page.extract_text(extraction_mode="layout")
            except Exception:  # a broken page shouldn't stop the book
                text = page.extract_text() or ""
            text = INDEX_MARK.sub("", text)
            text = "\n".join(line.rstrip() for line in text.splitlines())
            texts.append(re.sub(r"\n{3,}", "\n\n", text).strip())
        labels = guess_labels(texts, list(reader.page_labels))
        out.mkdir(parents=True, exist_ok=True)
        for old in out.glob("p*.txt"):
            old.unlink()
        for i, text in enumerate(texts, 1):
            (out / f"p{i:04d}.txt").write_text(
                f"[p.{labels[i - 1]} (PDF {i})]\n{text}\n"
            )
        toc = merge_chapter_numbers(outline(reader, reader.outline, labels))
        meta = {
            **stamp,
            "slug": slug,
            "title": title,
            "pages": len(reader.pages),
            "toc": toc,
        }
        meta_path.write_text(json.dumps(meta, indent=1, ensure_ascii=False))
        lines = [
            f"# {title}",
            "",
            f"{len(reader.pages)} PDF pages. Printed page (PDF page): title.",
            "",
        ]
        lines += [
            f"{'  ' * t['depth']}- p.{t['label']} (PDF {t['pdf']}): {t['title']}"
            for t in toc
        ]
        (out / "toc.md").write_text("\n".join(lines) + "\n")
        print(
            f"{slug}: {len(reader.pages)} pages, {len(toc)} contents entries -> {out}"
        )
        summary.append(meta)
    rows = [
        f"| `{m['slug']}` | {m['title']} | {m['pages']} | `{m['file']}` |"
        for m in summary
    ]
    (TEXT / "INDEX.md").write_text(
        "# Book text index (generated by scripts/books.py index; gitignored with backup/)\n\n"
        "| Slug | Title | PDF pages | File in backup/ |\n|---|---|---|---|\n"
        + "\n".join(rows)
        + "\n"
    )


# ---------------------------------------------------------------- search, toc, show (stdlib only)
@dataclass
class Book:
    slug: str
    meta: dict
    folder: Path

    def body(self) -> range:
        """PDF pages from printed page 1 up to the index: no contents, preface or index pages."""
        toc = self.meta["toc"]
        start = next((t["pdf"] for t in toc if t["label"] == "1"), 1)
        end = next(
            (t["pdf"] for t in toc if t["title"] == "Index" and t["pdf"] > start),
            self.meta["pages"] + 1,
        )
        return range(start, end)

    def chapter(self, pdf_page: int) -> str:
        """The deepest contents entry that starts at or before this page."""
        best = ""
        for t in self.meta["toc"]:
            if t["pdf"] <= pdf_page:
                best = t["title"]
        return best


def books(only: str | None) -> list[Book]:
    found = []
    for meta_path in sorted(TEXT.glob("*/meta.json")):
        meta = json.loads(meta_path.read_text())
        if only and meta["slug"] != only:
            continue
        found.append(Book(meta["slug"], meta, meta_path.parent))
    if not found:
        known = (
            ", ".join(sorted(p.parent.name for p in TEXT.glob("*/meta.json"))) or "none"
        )
        sys.exit(f"error: no indexed book{f' called {only}' if only else ''} (indexed: {known}). "
                 "Run: uv run scripts/books.py index")  # fmt: skip
    return found


def search(
    pattern: str, only: str | None, context: int, limit: int, everything: bool
) -> None:
    try:
        rx = re.compile(pattern, re.I)
    except re.error as e:
        sys.exit(f"error: bad regex: {e}")
    total = 0
    for book in books(only):
        hits = 0
        pages = range(1, book.meta["pages"] + 1) if everything else book.body()
        for n in pages:
            page_file = book.folder / f"p{n:04d}.txt"
            lines = page_file.read_text().splitlines()
            header, body = lines[0], lines[1:]
            matched = [i for i, line in enumerate(body) if rx.search(line)]
            if not matched:
                continue
            hits += 1
            total += 1
            if total > limit:
                continue
            pdf_page = int(page_file.stem[1:])
            print(f"\n{book.slug} {header[1:-1]}  {book.chapter(pdf_page)}")
            shown: set[int] = set()
            for i in matched:
                for j in range(max(0, i - context), min(len(body), i + context + 1)):
                    if j not in shown:
                        shown.add(j)
                        print(f"  {'>' if j == i else ' '} {body[j].strip()[:160]}")
        sys.stdout.flush()  # keep the summary after the results
        print(f"\n{book.slug}: {hits} page(s) match", file=sys.stderr)
    if total > limit:
        print(
            f"(showing the first {limit} of {total} pages; narrow the search or raise --max)",
            file=sys.stderr,
        )


def toc(only: str | None) -> None:
    for book in books(only):
        print((book.folder / "toc.md").read_text())


def show(slug: str, pdf_page: int) -> None:
    book = books(slug)[0]
    page = book.folder / f"p{pdf_page:04d}.txt"
    if not page.exists():
        sys.exit(f"error: {slug} has {book.meta['pages']} pages")
    print(page.read_text())


def images(slug: str, pdf_page: int) -> None:
    """Save the pictures embedded in one page (figures, screenshots) so they can be opened.
    Code listings are text: `show` prints them with their indentation."""
    try:
        import pypdf
    except ImportError:
        sys.exit(
            "error: images needs pypdf. Run it with: uv run scripts/books.py images ..."
        )
    book = books(slug)[0]
    reader = pypdf.PdfReader(BACKUP / book.meta["file"])
    if not 1 <= pdf_page <= len(reader.pages):
        sys.exit(f"error: {slug} has {len(reader.pages)} pages")
    page = reader.pages[pdf_page - 1]
    # Pages share one pool of pictures; keep only those this page draws (the "Do" operator).
    from pypdf.generic import ContentStream

    drawn = {
        str(op[0][0])
        for op in ContentStream(page.get_contents(), reader).operations
        if op[1] == b"Do"
    }
    out = book.folder / "img"
    out.mkdir(exist_ok=True)
    saved = []
    for k, key in enumerate(
        key
        for key in page.images.keys()  # noqa: SIM118 (iterating page.images gives images)
        if isinstance(key, str) and key in drawn
    ):
        img = page.images[key]
        path = out / f"p{pdf_page:04d}-{k + 1}{Path(img.name).suffix or '.png'}"
        path.write_bytes(img.data)
        saved.append(path)
    if not saved:
        print(f"PDF page {pdf_page} has no embedded pictures (text only).")
    for path in saved:
        print(path)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser(
        "index", help="extract every PDF in backup/ to per-page text (needs pypdf)"
    )
    i.add_argument(
        "--force", action="store_true", help="re-extract even if the PDF didn't change"
    )
    s = sub.add_parser(
        "search", help="regex search, case-insensitive, with page numbers"
    )
    s.add_argument("pattern")
    s.add_argument("--book", help="only this book (slug)")
    s.add_argument(
        "-C", "--context", type=int, default=0, help="lines of context around a match"
    )
    s.add_argument(
        "--max", type=int, default=25, help="most pages to print (default 25)"
    )
    s.add_argument(
        "--all",
        action="store_true",
        help="also search contents, preface and index pages",
    )
    t = sub.add_parser("toc", help="table of contents with page numbers")
    t.add_argument("--book", help="only this book (slug)")
    sh = sub.add_parser("show", help="print the text of one PDF page")
    sh.add_argument("book")
    sh.add_argument("pdf_page", type=int)
    im = sub.add_parser(
        "images", help="save one PDF page's pictures as files (needs pypdf)"
    )
    im.add_argument("book")
    im.add_argument("pdf_page", type=int)
    a = p.parse_args()
    if a.cmd == "index":
        index(a.force)
    elif a.cmd == "search":
        search(a.pattern, a.book, a.context, a.max, a.all)
    elif a.cmd == "toc":
        toc(a.book)
    elif a.cmd == "images":
        images(a.book, a.pdf_page)
    else:
        show(a.book, a.pdf_page)


if __name__ == "__main__":
    main()
