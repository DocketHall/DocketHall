# Copyright 2026 Ryan Hankins
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
"""Reads PDFs that people sent, as a short-lived program with fixed limits. ``separate_process.run_job`` starts it.

This file must not import the rest of the application: it is started for every PDF, and it reads untrusted
files without access to the server's settings or database.
"""
from collections import Counter
from collections.abc import Callable
import contextlib
import io
import json
import logging
import os
from pathlib import Path
import sys
from typing import Any

logger = logging.getLogger("pdf_document_worker")

MAX_PAGES = 1000
_MAX_INPUT_BYTES = 100 * 1024 * 1024  # the largest PDF any upload accepts; a job that may answer with more may read more
# Room for the text of 1,000 full pages. The web server holds text several times over while it reads it, unlike a file.
MAX_TEXT_BYTES = 30 * 1024 * 1024
# Text shorter than this may be only a page number, so ocr.py asks whether the page holds anything else
_SHORT_TEXT_CHARS = 200

# Takes the PDF and the options; returns what goes back as JSON, and a file if it makes one.
Job = Callable[..., tuple[Any, bytes]]


class Refused(ValueError):
    """The document breaks a rule. The message is for the person who sent it."""


# ------------------------------------------------------------------ jobs


def page_counts(data: bytes, sizes: list[int]) -> tuple[list[int | None], bytes]:
    """The number of pages in each of several PDFs, sent one after another. None for one that cannot be read."""
    # Imported here: slow to load.
    from pypdf import PdfReader

    counts: list[int | None] = []
    start = 0
    for size in sizes:
        try:
            counts.append(len(PdfReader(io.BytesIO(data[start : start + size])).pages))
        except Exception:
            logger.warning("Could not count the pages of a PDF", exc_info=True)
            counts.append(None)
        start += size
    return counts, b""


def joined(data: bytes, sizes: list[int], titles: list[str], most_pages: int) -> tuple[list[int], bytes]:
    """Several PDFs, sent one after another, as one with a bookmark for each. The first must open.

    Answers with the positions of the others that could not be read, which are left out.
    """
    # Imported here: slow to load.
    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter()
    left_out: list[int] = []
    start = 0
    for position, (size, title) in enumerate(zip(sizes, titles, strict=True)):
        part = io.BytesIO(data[start : start + size])
        start += size
        try:
            reader = PdfReader(part)
            first_page = len(writer.pages)
            if first_page + len(reader.pages) > most_pages:
                raise Refused(f"More than {most_pages} pages.")
            writer.append(reader)
            writer.add_outline_item(title=title, page_number=first_page)
        except (Refused, MemoryError):
            raise
        except Exception:
            if position == 0:
                raise
            logger.warning("Left out a PDF that could not be read", exc_info=True)
            left_out.append(position)
    out = io.BytesIO()
    writer.write(out)
    return left_out, out.getvalue()


def readable(data: bytes) -> tuple[bool, bytes]:
    """Whether the PDF opens and has pages. One locked with a password cannot be looked into, so it counts as readable."""
    # Imported here: slow to load.
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    if reader.is_encrypted and not reader.decrypt(""):
        return True, b""
    pages = 0
    for page in reader.pages:
        page.get_contents()
        pages += 1
    return pages > 0, b""


def _open(**source: Any) -> Any:
    # Imported here: slow to load.
    import pymupdf

    pymupdf.TOOLS.mupdf_display_errors(False)
    pymupdf.TOOLS.mupdf_display_warnings(False)
    return pymupdf.open(filetype="pdf", **source)


def _page_has_only_text(page) -> bool:
    """True when a page holds no images or drawings, so there is nothing for OCR to add."""
    try:
        return not page.get_images() and not page.get_drawings()
    except Exception:
        logger.debug("Could not inspect a page for images", exc_info=True)
        return False


def _layout_line(ln: dict, font_sizes: Counter[float]) -> dict | None:
    """One line's text and style, counting its size towards the body font."""
    spans = ln.get("spans", [])
    if not spans:
        return None
    ltext = "".join(sp.get("text", "") for sp in spans).strip()
    if not ltext:
        return None
    max_sz = max((float(sp.get("size", 0) or 0) for sp in spans), default=0.0)
    is_bold = any(
        bool((sp.get("flags", 0) or 0) & 16)
        or "bold" in str(sp.get("font", "")).lower()
        for sp in spans
    )
    x0 = float((ln.get("bbox") or [0])[0])
    if len(ltext) >= 20 and max_sz > 0:
        font_sizes[round(max_sz, 1)] += len(ltext)
    return {"text": ltext, "size": round(max_sz, 1), "bold": is_bold, "x0": round(x0, 1)}


def _page_layout_lines(page, font_sizes: Counter[float]) -> list[dict]:
    """The page's styled lines; a page whose layout cannot be read keeps the lines read before the fault."""
    p_lines: list[dict] = []
    try:
        pdata = page.get_text("dict")
        for blk in pdata.get("blocks", []):
            if blk.get("type") != 0:
                continue
            for ln in blk.get("lines", []):
                if line := _layout_line(ln, font_sizes):
                    p_lines.append(line)
    except Exception:
        logger.warning("Could not read the layout of a page", exc_info=True)
    return p_lines


def text(data: bytes) -> tuple[dict[str, Any], bytes]:
    """The text of each page, the style of each distinct line, and what OCR needs to know about the pages."""
    from .picture_pages import is_picture_with_typing

    font_sizes: Counter[float] = Counter()
    pages: list[dict] = []
    lines: dict[str, dict] = {}
    toc: list = []
    with _open(stream=data) as doc:
        if doc.needs_pass:
            raise Refused("This PDF is protected by a password. Save a copy without one and try again.")
        try:
            toc = doc.get_toc(simple=True) or []
        except Exception:
            logger.debug("Could not read the table of contents", exc_info=True)
        if len(doc) > MAX_PAGES:
            raise Refused(f"PDF exceeds maximum supported page count ({len(doc)} > {MAX_PAGES})")
        for page in doc:
            page_text = (page.get_text("text") or "").strip()
            is_short = len(" ".join(page_text.split())) < _SHORT_TEXT_CHARS
            pages.append({
                "text": page_text,
                "size": [float(page.rect.width), float(page.rect.height)],
                "only_text": is_short and _page_has_only_text(page),
                "typed_on_picture": is_picture_with_typing(page, len(page_text)),
            })
            for line in _page_layout_lines(page, font_sizes):
                lines.setdefault(line["text"], line)
    body_font_size = float(font_sizes.most_common(1)[0][0]) if font_sizes else None
    return {"pages": pages, "lines": list(lines.values()), "toc": toc, "body_font_size": body_font_size}, b""


def plain_text(data: bytes, max_chars: int) -> tuple[str, bytes]:
    """The text of the first pages, until there are ``max_chars`` characters, with a form feed between two pages."""
    chunks: list[str] = []
    total = 0
    with _open(stream=data) as doc:
        if doc.needs_pass:
            raise Refused("This PDF is protected by a password.")
        for page in doc:
            chunks.append(page.get_text("text") or "")
            total += len(chunks[-1]) + 1
            if total > max_chars:
                break
    return "\f".join(chunks), b""


def placed_words(data: bytes, only: str, max_words: int) -> tuple[list[list[list]], bytes]:
    """The pages that say `only`, each as its words: [left, bottom, right, text]. For reports whose columns are only places on the page."""
    pages: list[list[list]] = []
    total = 0
    with _open(stream=data) as doc:
        if doc.needs_pass:
            raise Refused("This PDF is protected by a password. Save a copy without one and try again.")
        for page in doc:
            if only not in page.get_text("text"):
                continue
            words = [[round(w[0], 1), round(w[3], 1), round(w[2], 1), w[4]] for w in page.get_text("words", sort=True)]
            total += len(words)
            if total > max_words:
                raise Refused("This PDF has too many words for one report.")
            pages.append(words)
    return pages, b""


def _lift_text(page: Any, scale: float) -> list[dict]:
    """Take the text off a page. Answers with its words, where they were in the image that will be drawn."""
    import pymupdf

    words = [(pymupdf.Rect(w[:4]) * page.rotation_matrix * scale, w[4]) for w in page.get_text("words")]
    page.add_redact_annot(page.rect * page.derotation_matrix, fill=False)
    page.apply_redactions(images=0, graphics=0, text=0)  # 0 keeps pictures and lines, and for text it means remove
    return [{"text": text, "x0": box.x0, "y0": box.y0, "x1": box.x1, "y1": box.y1} for box, text in words]


def page_image(_data: bytes, path: str, page: int, scale: float, lift_text: bool = False) -> tuple[list[dict] | None, bytes]:
    """One page of the PDF at ``path``, drawn in gray as a PNG.

    With ``lift_text`` its typed text is left out of the image, and is the answer instead.
    """
    # Imported here: slow to load.
    import pymupdf

    with _open(filename=path) as doc:
        drawn = doc[page]
        typed = _lift_text(drawn, scale) if lift_text else None
        pix = drawn.get_pixmap(matrix=pymupdf.Matrix(scale, scale), colorspace=pymupdf.csGRAY)
        return typed, pix.tobytes("png")


# ------------------------------------------------------------------ the program


def _limit_resources(cpu_seconds: int, memory_bytes: int) -> None:
    # Imported here: only Unix has it.
    import resource

    for kind, value in ((resource.RLIMIT_CPU, cpu_seconds), (resource.RLIMIT_AS, memory_bytes)):
        # Not every platform enforces both; the caller's time limit always applies.
        with contextlib.suppress(OSError, ValueError):
            resource.setrlimit(kind, (value, value))
    # When memory runs out, Linux ends this process and not the web server
    with contextlib.suppress(OSError):
        Path("/proc/self/oom_score_adj").write_text("1000")


def _answer(jobs: dict[str, Job], answer_bytes: int) -> tuple[dict[str, Any], bytes]:
    most_bytes = max(_MAX_INPUT_BYTES, answer_bytes)
    asked = json.loads(sys.stdin.buffer.readline())
    try:
        data = sys.stdin.buffer.read(most_bytes + 1)
        if len(data) > most_bytes:
            raise Refused(f"This PDF is larger than {most_bytes // 1024**2} MB.")
        result, made = jobs[asked["job"]](data, **asked["options"])
    except Refused as exc:
        return {"refused": str(exc)}, b""
    except (MemoryError, ImportError):  # a library that no longer fits in memory fails to load
        return {"too_complex": True}, b""
    except Exception:
        logger.warning("Could not read a PDF", exc_info=True)
        return {"unreadable": True}, b""
    return {"result": result}, made


def _fits(line_bytes: int, file_bytes: int, most_bytes: int) -> bool:
    return line_bytes <= MAX_TEXT_BYTES and line_bytes + file_bytes <= most_bytes


def serve(jobs: dict[str, Job]) -> None:
    """Do one job. Arguments: CPU seconds, memory bytes, and the most bytes to answer with.

    Standard input is a line of JSON, then the PDF. The answer is a line of JSON, then the file that was made.
    """
    cpu_seconds, memory_bytes, answer_bytes = (int(value) for value in sys.argv[1:4])
    _limit_resources(cpu_seconds, memory_bytes)
    # Libraries report damaged files on standard output, which carries the answer
    out = os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)
    answer, made = _answer(jobs, answer_bytes)
    line = json.dumps(answer).encode("ascii")
    if not _fits(len(line), len(made), answer_bytes):
        line, made = b'{"too_complex": true}', b""
    with out:
        out.write(line + b"\n")
        out.write(made)


if __name__ == "__main__":
    serve({"page_counts": page_counts, "readable": readable, "text": text, "plain_text": plain_text, "placed_words": placed_words, "page_image": page_image, "joined": joined})
