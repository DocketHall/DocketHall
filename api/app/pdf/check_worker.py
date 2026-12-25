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

"""The PDF and Office accessibility checks themselves, run by check.py as a short-lived program with fixed limits.

This file must not import the application: it is started for every check, and it reads untrusted files
without access to the server's settings or database.
"""
import contextlib
from collections.abc import Callable, Iterable, Iterator
import io
import json
import logging
import os
import posixpath
import re
import sys
from typing import Any
import zipfile

from defusedxml.ElementTree import fromstring as safe_fromstring
import pymupdf as fitz
from pypdf import PdfReader

logger = logging.getLogger("pdf_check_worker")

_MAX_INPUT_BYTES = 100 * 1024 * 1024  # the largest PDF any upload accepts


class UnreadablePdfError(ValueError):
    pass


def _resolve(obj: Any) -> Any:
    try:
        return obj.get_object()
    except Exception:
        logger.debug("Could not resolve a PDF object", exc_info=True)
        return obj


NEEDS_REVIEW = "Needs human review"
_NEEDS_REVIEW_DETAIL = "No problems found by automatic checks, needs human review."
_MAX_CONTENT_SCAN_BYTES = 40 * 1024 * 1024
_MAX_FORM_FIELDS = 5000
_FULL_PAGE = 0.85  # how much of a page a scanned sheet covers
_HEADING_ROLES = frozenset({"H", "H1", "H2", "H3", "H4", "H5", "H6", "Title"})
# Warnings that the strict publishing policy treats as failures
_STRICT_WARNINGS = frozenset({"alt_text", "title_match", "tag_content", "headings"})
_PLACEHOLDER_ALT = frozenset({"alternative text", "alt text", "alt", "image", "picture", "photo", "graphic", "figure", "logo"})
_PLACEHOLDER_TITLE_RE = re.compile(
    r"^(untitled.*|document\s*\d*|binder\s*\d*|presentation\s*\d*|book\s*\d*|scan(ned)?[\s_-]*\d*|request|"
    r"microsoft (word|excel|powerpoint) - .*|.*\btemplate\b.*|.*\.(pdf|docx?|xlsx?|pptx?|indd|pub))$",
    re.IGNORECASE,
)
_TITLE_STOPWORDS = frozenset({
    "the", "and", "for", "of", "agenda", "packet", "minutes", "meeting", "document", "city",
    "regular", "special", "work", "session", "workshop", "draft", "final", "approved",
})
# Different bodies share these words, so one of them in common does not mean the titles agree
_WEAK_TITLE_WORDS = frozenset({"committee", "commission", "council", "board"})
_MONTHS = (
    "january", "february", "march", "april", "may", "june",
    "july", "august", "september", "october", "november", "december",
)
_MONTH = "|".join(f"{m[:3]}(?:{m[3:]})?" if m != "may" else m for m in _MONTHS) + "|sept"
_TITLE_DATE_RE = re.compile(
    r"(?<!\d)(?:(?P<y1>(?:19|20)\d\d)[-_./](?P<m1>\d{1,2})[-_./](?P<d1>\d{1,2})"
    r"|(?P<m2>\d{1,2})[-_./](?P<d2>\d{1,2})[-_./](?P<y2>(?:19|20)\d\d)"
    r"|(?P<m3>[01]\d)(?P<d3>[0-3]\d)(?P<y3>(?:19|20)\d\d)"
    rf"|\b(?P<m4>{_MONTH})\.?\s+(?P<d4>\d{{1,2}})(?:st|nd|rd|th)?,?\s+(?P<y4>(?:19|20)\d\d))(?!\d)",
    re.IGNORECASE,
)
_MEETING_PAPER_RE = re.compile(r"\b(?:agenda|packet|minutes|meeting)\b", re.IGNORECASE)
_PAGE_NUMBER_RE = re.compile(r"(?:page\s+)?\d{1,4}(?:\s*(?:of|/)\s*\d{1,4})?", re.IGNORECASE)


def is_placeholder_title(title: str) -> bool:
    return bool(_PLACEHOLDER_TITLE_RE.match((title or "").strip()))


def is_placeholder_alt(alt: str) -> bool:
    text = (alt or "").strip().lower()
    return (
        not text.strip(".\u2026 ")
        or text in _PLACEHOLDER_ALT
        or bool(re.fullmatch(r"[\w -]+\.(png|jpe?g|gif|webp|tiff?|bmp|svg)", text))
    )


def _title_dates(value: str) -> tuple[set[tuple[int, int, int]], str]:
    """The full dates in a title, and the title without them."""
    dates = set()
    for match in _TITLE_DATE_RE.finditer(value):
        year, month, day = next(
            (match[f"y{n}"], match[f"m{n}"], match[f"d{n}"]) for n in "1234" if match[f"y{n}"]
        )
        number = int(month) if month.isdigit() else [m[:3] for m in _MONTHS].index(month[:3].lower()) + 1
        dates.add((int(year), number, int(day)))
    return dates, _TITLE_DATE_RE.sub(" ", value)


def titles_disagree(title: str, expected: str) -> bool:
    """True when a PDF title shares no meaningful word or number with the record it is filed under.

    The papers of one meeting also disagree with those of a meeting on another date.
    """
    def words(value: str) -> set[str]:
        return {w for w in re.findall(r"[a-z0-9]+", value.lower()) if len(w) > 2} - _TITLE_STOPWORDS

    my_dates, my_words = _title_dates(title or "")
    their_dates, their_words = _title_dates(expected or "")
    if my_dates and their_dates and not my_dates & their_dates and _MEETING_PAPER_RE.search(f"{title} {expected}".replace("_", " ")):
        return True
    mine, theirs = words(my_words) - _WEAK_TITLE_WORDS, words(their_words) - _WEAK_TITLE_WORDS
    if not mine or not theirs:
        return False
    return not mine & theirs


def analyze_structure(reader: PdfReader) -> dict[str, Any]:  # noqa: C901, PLR0912, PLR0915
    """Walk the tag tree: tagged content count, headings, figures and tables.

    ``marks`` holds the numbers of the marked content the tree refers to, by page number (0 when the tree names no
    page) or by the object number of the form they are in. It is None when the tree is too large to read whole.
    """
    marks: dict[Any, set[int]] = {}
    out: dict[str, Any] = {"content_refs": 0, "headings": 0, "figures": [], "tables": [], "marks": marks}
    root = _resolve(reader.trailer.get("/Root")) or {}
    tree = _resolve(root.get("/StructTreeRoot"))
    if not isinstance(tree, dict):
        return out
    role_map = _resolve(tree.get("/RoleMap")) or {}
    try:
        page_numbers: dict = {
            ref.idnum: n for n, page in enumerate(reader.pages, 1) if (ref := page.indirect_reference) is not None
        }
    except Exception:
        logger.debug("Could not number the pages", exc_info=True)
        page_numbers = {}

    def standard_role(name: str) -> str:
        for _ in range(5):
            if name not in role_map:
                break
            name = str(role_map[name])
        return name.lstrip("/")

    seen: set[int] = set()
    # (node, table it sits in, row it sits in, page number)
    stack: list[tuple[Any, dict | None, dict | None, int]] = [(tree.get("/K"), None, None, 0)]
    while stack and len(seen) < 500_000:
        ref, table, row, page = stack.pop()
        idnum = getattr(ref, "idnum", None)
        node = _resolve(ref)
        if isinstance(node, list):
            stack.extend((child, table, row, page) for child in reversed(node))
            continue
        if isinstance(node, int):
            out["content_refs"] += 1
            marks.setdefault(page, set()).add(int(node))
            continue
        if not isinstance(node, dict):
            continue
        marker = idnum if idnum is not None else id(node)
        if marker in seen:
            continue
        seen.add(marker)
        pg = node.raw_get("/Pg") if "/Pg" in node and hasattr(node, "raw_get") else None
        page = page_numbers.get(getattr(pg, "idnum", None), page)
        if node.get("/Type") in ("/MCR", "/OBJR"):
            out["content_refs"] += 1
            if isinstance(number := node.get("/MCID"), int):
                form = getattr(node.raw_get("/Stm"), "idnum", None) if "/Stm" in node and hasattr(node, "raw_get") else None
                marks.setdefault(page if form is None else ("form", form), set()).add(int(number))
            continue
        role = standard_role(str(node.get("/S") or ""))
        if role in _HEADING_ROLES:
            out["headings"] += 1
        elif role == "Figure":
            alt = node.get("/Alt")
            if alt is None:
                alt = node.get("/ActualText")
            out["figures"].append({"alt": None if alt is None else str(_resolve(alt)), "page": page})
        elif role == "Table":
            table = {"rows": [], "headers": 0, "page": page}
            row = None
            out["tables"].append(table)
        elif role == "TR" and table is not None:
            row = {"cells": 0}
            table["rows"].append(row)
        elif role in ("TH", "TD") and row is not None:
            row["cells"] += 1
            if role == "TH" and table is not None:
                table["headers"] += 1
        if "/K" in node:
            stack.append((node.raw_get("/K") if hasattr(node, "raw_get") else node.get("/K"), table, row, page))
    if stack:
        out["marks"] = None
    return out


def table_needs_headers(table: dict[str, Any]) -> bool:
    """At least 2 rows by 2 columns: smaller tagged tables are often only layout."""
    rows = table["rows"]
    return len(rows) >= 2 and max((r["cells"] for r in rows), default=0) >= 2


_TOKEN_RE = re.compile(
    rb"%[^\r\n]*"
    rb"|\((?:\\.|[^\\()]|\((?:\\.|[^\\()])*\))*\)"
    rb"|<<|>>"
    rb"|<[0-9A-Fa-f\s]*>"
    rb"|\bBI\b.*?\bEI\b"
    rb"|/[^\s()<>\[\]{}/%]*"
    rb"|[\[\]]"
    rb"|[^\s()<>\[\]{}/%]+",
    re.DOTALL,
)


# What the marks around a piece of drawn text or a picture say about it
TAGGED = "tagged"
DECORATION = "decoration"
NOT_IN_TREE = "not in tree"  # numbered like tagged content, but the tag tree does not refer to it
LOOSE = "loose"


def _mark_number(operands: list[bytes], properties: Any) -> int | None:
    """The number (MCID) that the operands of a BDC give, directly or through a named property list."""
    if b"/MCID" in operands:
        number = operands[operands.index(b"/MCID") + 1:][:1]
        return int(number[0]) if number and number[0].isdigit() else None
    if len(operands) >= 2 and operands[-1][:1] == b"/":
        named = _resolve(properties.get(operands[-1].decode("latin-1")))
        if isinstance(named, dict) and isinstance(named.get("/MCID"), int):
            return int(named["/MCID"])
    return None


def drawings(  # noqa: C901, PLR0912
    data: bytes, resources: Any, marks: set[int] | None
) -> Iterator[tuple[int, int, str, Any]]:
    """Each piece of text, picture or form a content stream draws.

    Gives where its instruction starts and ends, what its marks say, and the picture or form object if it is one.
    ``marks`` are the numbers the tag tree refers to on this stream, or None to accept them all.
    """
    resources = _resolve(resources) or {}
    xobjects = _resolve(resources.get("/XObject")) or {}
    properties = _resolve(resources.get("/Properties")) or {}
    around: list[str] = []
    operands: list[bytes] = []
    start = 0
    for match in _TOKEN_RE.finditer(data):
        token = match.group()
        first = token[:1]
        if first == b"%":
            continue
        if not operands:
            start = match.start()
        if first in b"(</[]>+-." or first.isdigit():
            operands.append(token)
            continue
        state = next((s for s in (DECORATION, TAGGED, NOT_IN_TREE) if s in around), LOOSE)
        if token in (b"BMC", b"BDC"):
            tag = next((t for t in operands if t[:1] == b"/"), b"")
            number = _mark_number(operands, properties) if token == b"BDC" else None
            if tag == b"/Artifact":
                around.append(DECORATION)
            elif number is not None:
                around.append(TAGGED if marks is None or number in marks else NOT_IN_TREE)
            else:
                around.append("")
        elif token == b"EMC":
            if around:
                around.pop()
        elif token in (b"Tj", b"TJ", b"'", b'"'):
            if any(t[:1] in (b"(", b"<") and t.strip(b"()<> \r\n") for t in operands):
                yield start, match.end(), state, None
        elif first == b"B" and token.startswith(b"BI") and token.endswith(b"EI"):
            yield start, match.end(), state, None
        elif token == b"Do" and operands:
            name = operands[-1].decode("latin-1")
            if name in xobjects:
                yield start, match.end(), state, xobjects.raw_get(name) if hasattr(xobjects, "raw_get") else xobjects[name]
        operands = []


def marks_on(structure: dict[str, Any], place: Any) -> set[int] | None:
    """The numbers the tag tree refers to on a page, given by its number."""
    marks = structure["marks"]
    return None if marks is None else marks.get(place, set()) | marks.get(0, set())


def _states_on_stream(
    data: bytes, resources: Any, marks: set[int] | None, structure: dict[str, Any], budget: list[int], depth: int = 0
) -> set[str]:
    """What the marks say about the text and pictures on a stream. Stops at the first one outside every mark."""
    budget[0] -= len(data)
    found: set[str] = set()
    if budget[0] < 0:
        return found
    for _, _, state, ref in drawings(data, resources, marks):
        obj = _resolve(ref)
        if state == LOOSE and obj is not None and obj.get("/Subtype") != "/Image":
            if obj.get("/Subtype") == "/Form" and depth < 4:
                in_form = None if marks is None else marks | structure["marks"].get(("form", getattr(ref, "idnum", None)), set())
                found |= _states_on_stream(obj.get_data(), obj.get("/Resources"), in_form, structure, budget, depth + 1)
        else:
            found.add(state)
        if LOOSE in found:
            break
    return found


def redraw(doc: Any, number: int, reader: PdfReader, structure: dict[str, Any], keep: frozenset[str]) -> Any:
    """The page (from 1) of an open document with only the text and pictures whose marks are in ``keep``."""
    page = doc[number - 1]
    data = page.read_contents()
    kept, at = [], 0
    for start, end, state, _ in drawings(data, reader.pages[number - 1].get("/Resources"), marks_on(structure, number)):
        if state not in keep:
            kept.append(data[at:start])
            at = end
    if not kept:
        return page
    xref = doc.get_new_xref()
    doc.update_object(xref, "<<>>")
    doc.update_stream(xref, b"".join([*kept, data[at:]]))
    page.set_contents(xref)
    return doc.reload_page(page)


def left_out_of_tree(doc: Any, number: int, reader: PdfReader, structure: dict[str, Any]) -> bool:
    """Whether the page (from 1) has marked text that the tag tree does not refer to, other than a page number.

    Changes the open document. PDFs made by this app before page numbers were marked as decoration have such text.
    """
    text = redraw(doc, number, reader, structure, frozenset({NOT_IN_TREE})).get_text("text").strip()
    return not _PAGE_NUMBER_RE.fullmatch(" ".join(text.split()))


def untagged_pages(reader: PdfReader, structure: dict[str, Any], pdf_bytes: bytes) -> tuple[list[int], bool]:
    """1-based pages with content outside the tags, and whether every page was inspected."""
    budget = [_MAX_CONTENT_SCAN_BYTES]
    found: list[int] = []
    complete = True
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        for number, page in enumerate(reader.pages, 1):
            try:
                contents = page.get_contents()
                if contents is not None:
                    states = _states_on_stream(
                        contents.get_data(), page.get("/Resources"), marks_on(structure, number), structure, budget
                    )
                    if LOOSE in states or (NOT_IN_TREE in states and left_out_of_tree(doc, number, reader, structure)):
                        found.append(number)
            except Exception:
                logger.debug("Could not inspect the content of page %s", number, exc_info=True)
                complete = False
            if budget[0] < 0:
                return found, False
    return found, complete


def _is_mostly_picture(page: Any, share: float = 0.4) -> bool:
    area = abs(page.rect.width * page.rect.height) or 1
    return sum(abs(fitz.Rect(i["bbox"]).get_area()) for i in page.get_image_info()) / area > share


def image_only_pages(pdf_bytes: bytes) -> tuple[list[int], int]:
    """1-based pages that are pictures with no real text, and how many pages have any text at all."""
    pictures: list[int] = []
    with_text = 0
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        for number, page in enumerate(doc, 1):
            text = (page.get_text("text") or "").strip()
            if text:
                with_text += 1
            if len(text) < 20 and (_is_mostly_picture(page) or len(page.get_drawings()) > 200):
                pictures.append(number)
    return pictures, with_text


def barely_typed_pages(pdf_bytes: bytes) -> list[int]:
    """1-based pages that are almost all picture with only a line or so of text, as a stamped scan is."""
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        return [
            number for number, page in enumerate(doc, 1)
            if _is_mostly_picture(page, _FULL_PAGE) and 20 <= len((page.get_text("text") or "").strip()) < 100
        ]


def recognised_pages(pdf_bytes: bytes) -> list[int]:
    """1-based pages that are pictures whose only text is hidden behind them, as OCR leaves it."""
    found: list[int] = []
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        for number, page in enumerate(doc, 1):
            if not page.get_images() or not _is_mostly_picture(page):
                continue
            hidden = visible = 0
            for span in page.get_texttrace():
                count = sum(1 for char in span["chars"] if not chr(char[0]).isspace())
                if span["type"] == 3:  # drawn invisibly
                    hidden += count
                else:
                    visible += count
            if hidden and visible < 20:
                found.append(number)
    return found


def format_page_list(pages: list[int]) -> str:
    """1-based page numbers, compactly: [2, 5, 6, 7] -> '2, 5-7'."""
    ranges: list[list[int]] = []
    for num in sorted(set(pages)):
        if ranges and num == ranges[-1][1] + 1:
            ranges[-1][1] = num
        else:
            ranges.append([num, num])
    return ", ".join(str(lo) if lo == hi else f"{lo}-{hi}" for lo, hi in ranges)


def _check(check_id: str, label: str, status: str, detail: str) -> dict[str, str]:
    return {"id": check_id, "label": label, "status": status, "detail": detail}


def _encrypted_report(filename: str, opens_without_password: bool) -> dict[str, Any]:
    detail = (
        "This PDF is locked against some changes, so it was not checked. A screen reader may still read it. "
        "Save a copy without the lock and check that."
        if opens_without_password else
        "PDF is encrypted/password-protected and cannot be inspected or read reliably by screen readers."
    )
    return _with_strict_result({
        "filename": filename or "document.pdf",
        "page_count": 0,
        "compliant": False,
        "summary": "Non-Compliant",
        "score": 0,
        "checks": [
            _check(
                "encryption",
                "Unencrypted / Assistive-Technology Access",
                "fail",
                detail,
            )
        ],
    })


def _title_checks(root: Any, meta: Any, filename: str, expected_title: str) -> list[dict[str, str]]:
    """Document Title + DisplayDocTitle (WCAG 2.4.2)."""
    raw_title = getattr(meta, "title", None)
    title = raw_title.strip() if isinstance(raw_title, str) else ""  # not a null or a number
    vp = _resolve(root.get("/ViewerPreferences"))
    display_title = bool(isinstance(vp, dict) and vp.get("/DisplayDocTitle"))
    stem = os.path.splitext(os.path.basename(filename or ""))[0].strip().lower()
    if title and (is_placeholder_title(title) or (stem and title.lower() == stem and ("_" in title or title.isdigit()))):
        status = "fail"
        detail = f'The title "{title[:80]}" is a file or template name. Replace it with a title that says what the document is.'
    elif title and display_title:
        status, detail = "pass", f'Title is set ("{title[:80]}") with DisplayDocTitle enabled.'
    elif title:
        status, detail = "warn", f'Title is set ("{title[:80]}"), but DisplayDocTitle preference is off.'
    else:
        status, detail = "fail", "Missing PDF /Title metadata. Set a descriptive Document Title before exporting."
    checks = [_check("title", "Document Title & Window Title (WCAG 2.4.2)", status, detail)]

    # A record still called by its file name says nothing about what its title should be
    if title and expected_title and not is_placeholder_title(expected_title) and titles_disagree(title, expected_title):
        checks.append(_check(
            "title_match",
            "Title Matches the Record (WCAG 2.4.2)",
            "warn",
            f'The PDF calls itself "{title[:80]}" but is filed as "{expected_title[:80]}". Check that the title names this document.',
        ))
    return checks


def _language_check(root: Any) -> dict[str, str]:
    """Document Language (WCAG 3.1.1)."""
    lang = str(root.get("/Lang") or "").strip()[:80]
    label = "Document Language (WCAG 3.1.1)"
    if lang:
        return _check("language", label, "pass", f'Document language tag is set ("{lang}").')
    return _check("language", label, "fail", "Missing /Lang tag on PDF catalog. Screen readers need a primary language (e.g. en-US).")


def _tagged_check(is_marked: bool, has_struct: bool, context_note: str) -> dict[str, str]:
    """Tagged PDF & Reading Structure (WCAG 1.3.1 / PDF/UA)."""
    label = "Tagged PDF & Reading Order Structure (WCAG 1.3.1)"
    if is_marked and has_struct:
        return _check("tagged", label, "pass", "PDF is marked as Tagged and includes a StructTreeRoot tag hierarchy.")
    if is_marked or has_struct:
        missing = "/StructTreeRoot" if is_marked else "/MarkInfo << /Marked true >>"
        return _check(
            "tagged", label, "fail",
            f"Partial tag metadata found (missing {missing}); PDF is not reliably tagged for screen readers. Export with full Tagged PDF / accessibility tags enabled.",
        )
    detail = (
        "PDF is untagged (no MarkInfo/StructTreeRoot). Without tags, screen readers cannot reliably "
        "navigate headings, lists, or tables. Re-export from Word/InDesign/Acrobat with 'Tagged PDF' enabled."
    )
    if context_note:
        detail = f"{detail} {context_note}"
    return _check("tagged", label, "fail", detail)


def _text_check(pdf_bytes: bytes, page_count: int) -> dict[str, str]:
    """Selectable text on every page (WCAG 1.1.1 / 1.4.5)."""
    label = "Selectable Text / OCR (WCAG 1.4.5)"
    try:
        pictures, with_text = image_only_pages(pdf_bytes)
        recognised = recognised_pages(pdf_bytes)
        stamped = [n for n in barely_typed_pages(pdf_bytes) if n not in recognised]
    except Exception:
        logger.warning("Unable to read PDF page text", exc_info=True)
        pictures, with_text, recognised, stamped = [], -1, [], []
    if page_count == 0:
        return _check("text", label, "fail", "PDF contains 0 pages.")
    if with_text < 0:
        return _check("text", label, "fail", "The page text could not be read.")
    if pictures:
        return _check("text", label, "fail", f"Page(s) {format_page_list(pictures)} are pictures with no selectable text.")
    if not with_text:
        return _check("text", label, "fail", "No selectable text found on any page.")
    if recognised:
        return _check(
            "text", label, "warn",
            f"Page(s) {format_page_list(recognised)} are pictures with text added by OCR, which can be wrong. "
            "Compare names, amounts and dates with the picture.",
        )
    if stamped:
        return _check(
            "text", label, "warn",
            f"Page(s) {format_page_list(stamped)} are almost all picture, with very little text. "
            "If a page is a scan, a screen reader cannot read its words.",
        )
    return _check("text", label, "pass", f"Checked all {page_count} page(s); none is an image without text.")


def _tag_tree_checks(reader: PdfReader, page_count: int, pdf_bytes: bytes) -> list[dict[str, str]]:
    """Tag tree content, figures, tables and headings."""
    try:
        structure = analyze_structure(reader)
        loose, complete = untagged_pages(reader, structure, pdf_bytes)
    except Exception:
        logger.warning("Unable to inspect the tag tree", exc_info=True)
        return [_check("tag_content", "Tagged Content (WCAG 1.3.1)", "fail", "The tag tree is damaged and could not be read.")]

    checks = [_tag_content_check(structure, loose, complete)]
    checks += _alt_text_checks(structure["figures"])
    checks += _table_header_checks(structure["tables"])
    if page_count > 1 and not structure["headings"]:
        checks.append(_check(
            "headings", "Headings (WCAG 1.3.1)", "fail" if page_count > 4 else "warn",
            f"A {page_count}-page document with no tagged headings.",
        ))
    return checks


def _tag_content_check(structure: dict[str, Any], loose: list[int], complete: bool) -> dict[str, str]:
    label = "Tagged Content (WCAG 1.3.1, 1.3.2)"
    if not structure["content_refs"]:
        return _check("tag_content", label, "fail", "The tag tree is empty: no page content is tagged.")
    if loose:
        return _check("tag_content", label, "fail", f"Page(s) {format_page_list(loose)} have text or images outside the tags.")
    if not complete:
        return _check("tag_content", label, "warn", "The document is too large to check every page for untagged content.")
    return _check("tag_content", label, "pass", "Page text and images are inside tags or marked as decoration.")


def _alt_text_checks(figures: list[dict[str, Any]]) -> list[dict[str, str]]:
    """No check at all for a document without figures."""
    missing = [f for f in figures if f["alt"] is None or not f["alt"].strip(".\u2026 ")]
    vague = [f for f in figures if f not in missing and is_placeholder_alt(f["alt"])]
    label = "Image Descriptions (WCAG 1.1.1)"
    if missing:
        where = [f["page"] for f in missing if f["page"]]
        return [_check("alt_text", label, "fail",
            f"{len(missing)} of {len(figures)} image(s) have no description"
            + (f" (page(s) {format_page_list(where)})." if where else "."))]
    if vague:
        return [_check("alt_text", label, "warn",
            f'{len(vague)} image description(s) are placeholders such as "{vague[0]["alt"][:40]}".')]
    if figures:
        return [_check("alt_text", label, "pass", f"All {len(figures)} tagged image(s) have a description. Check that each is accurate.")]
    return []


def _table_header_checks(tables: list[dict[str, Any]]) -> list[dict[str, str]]:
    """No check at all for a document without tables."""
    headless = [t for t in tables if not t["headers"]]
    serious = [t for t in headless if table_needs_headers(t)]
    label = "Table Header Cells (WCAG 1.3.1)"
    if serious:
        where = [t["page"] for t in serious if t["page"]]
        return [_check("table_headers", label, "fail",
            f"{len(serious)} table(s) have no header cells" + (f" (page(s) {format_page_list(where)})." if where else "."))]
    if headless:
        return [_check("table_headers", label, "warn",
            f"{len(headless)} small table(s) have no header cells. Confirm they are used only for layout.")]
    if tables:
        return [_check("table_headers", label, "pass", "Tagged tables have header cells.")]
    return []


def _bookmarks_check(root: Any, page_count: int) -> dict[str, str]:
    """Navigation Bookmarks for Multi-Page PDFs (WCAG 2.4.5)."""
    label = "Navigation Bookmarks (WCAG 2.4.5)"
    has_outlines = "/Outlines" in root
    if page_count <= 1 or has_outlines:
        return _check(
            "bookmarks", label, "pass",
            "Single-page document." if page_count <= 1 else "Document includes PDF outlines/bookmarks for navigation.",
        )
    return _check(
        "bookmarks", label, "warn",
        f"Multi-page PDF ({page_count} pages) has no /Outlines bookmarks; adding heading bookmarks helps keyboard/screen-reader navigation.",
    )


def _unlabeled_fields(fields: Any) -> int:
    """How many form fields have no label, however deep in groups they are.

    A field with named fields under it is a group. Boxes under a field that have no name of their own are places
    where that one field is drawn, and share its label.
    """
    missing = 0
    seen: set[int] = set()
    stack = list(fields)
    while stack and len(seen) < _MAX_FORM_FIELDS:
        ref = stack.pop()
        key = getattr(ref, "idnum", None) or id(ref)
        field = _resolve(ref)
        if key in seen or not isinstance(field, dict):
            continue
        seen.add(key)
        kids = [k for k in _resolve(field.get("/Kids")) or [] if "/T" in (_resolve(k) or {})]
        if kids:
            stack.extend(kids)
        elif not str(field.get("/TU") or "").strip():
            missing += 1
    return missing


def _form_label_checks(root: Any) -> list[dict[str, str]]:
    """Form Field Labels if AcroForm present (WCAG 4.1.2)."""
    acro = _resolve(root.get("/AcroForm"))
    if not (isinstance(acro, dict) and acro.get("/Fields")):
        return []
    missing_tu = _unlabeled_fields(_resolve(acro.get("/Fields")) or [])
    label = "Interactive Form Field Tooltips (WCAG 4.1.2)"
    if missing_tu == 0:
        return [_check("forms", label, "pass", "All inspected PDF form fields include accessible /TU tooltips.")]
    return [_check("forms", label, "fail", f"{missing_tu} PDF form field(s) are missing accessible /TU tooltip labels.")]


def _with_strict_result(report: dict[str, Any]) -> dict[str, Any]:
    """Add what the strict publishing policy decides: these warnings mean a person cannot use part of the file."""
    blockers = [
        c["id"] for c in report["checks"]
        if c["status"] == "fail" or (c["status"] == "warn" and c["id"] in _STRICT_WARNINGS)
    ]
    return {**report, "strict_compliant": bool(report["compliant"]) and not blockers, "strict_blockers": blockers}


def _score_report(filename: str, page_count: int, is_tagged: bool, checks: list[dict[str, str]]) -> dict[str, Any]:
    total = len(checks)
    points = sum(1.0 if c["status"] == "pass" else (0.5 if c["status"] == "warn" else 0.0) for c in checks)
    score = int(round((points / total) * 100)) if total else 0
    fail_count = sum(1 for c in checks if c["status"] == "fail")
    warn_count = sum(1 for c in checks if c["status"] == "warn")
    summary = NEEDS_REVIEW if fail_count == 0 and warn_count == 0 else ("Needs Attention" if fail_count == 0 else "Non-Compliant")

    return _with_strict_result({
        "filename": filename or "document.pdf",
        "page_count": page_count,
        "is_tagged": is_tagged,
        "compliant": fail_count == 0 and is_tagged,
        "summary": summary,
        "detail": _NEEDS_REVIEW_DETAIL if summary == NEEDS_REVIEW else "Automatic checks found problems.",
        "needs_human_review": True,
        "score": score,
        "checks": checks,
    })


def inspect_pdf(
    pdf_bytes: bytes, filename: str = "", context_note: str = "", expected_title: str = ""
) -> dict[str, Any]:
    """Run automatic accessibility checks. Passing them is not conformance: a person still has to review."""
    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
    except Exception as exc:
        raise UnreadablePdfError(str(exc)) from exc

    if reader.is_encrypted:
        opens = False
        with contextlib.suppress(Exception):  # an unknown kind of lock counts as closed
            opens = bool(reader.decrypt(""))
        return _encrypted_report(filename, opens)

    root = _resolve(reader.trailer.get("/Root")) or {}
    meta: dict = reader.metadata or {}
    page_count = len(reader.pages)

    checks = _title_checks(root, meta, filename, expected_title)
    checks.append(_language_check(root))
    mark_info = _resolve(root.get("/MarkInfo"))
    is_marked = bool(isinstance(mark_info, dict) and mark_info.get("/Marked"))
    has_struct = "/StructTreeRoot" in root
    checks.append(_tagged_check(is_marked, has_struct, context_note))
    checks.append(_text_check(pdf_bytes, page_count))
    if is_marked and has_struct:
        checks += _tag_tree_checks(reader, page_count, pdf_bytes)
    checks.append(_bookmarks_check(root, page_count))
    checks += _form_label_checks(root)
    return _score_report(filename, page_count, bool(is_marked and has_struct), checks)


OFFICE_EXTENSIONS = frozenset({".docx", ".xlsx", ".pptx"})
_MAX_OFFICE_PART_BYTES = 20 * 1024 * 1024
_MAX_OFFICE_TOTAL_BYTES = 60 * 1024 * 1024
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
_P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
_R_ID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


def relationship_targets(rels, part: str) -> dict[str, tuple[str, bool]]:
    """Relationship id -> (target, is_external) from the .rels of ``part``, with internal targets as ZIP names."""
    folder = posixpath.dirname(part)
    out: dict[str, tuple[str, bool]] = {}
    for rel in (rels if rels is not None else []):
        target = rel.get("Target") or ""
        external = rel.get("TargetMode") == "External"
        if not external:
            target = target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join(folder, target))
        out[rel.get("Id") or ""] = (target, external)
    return out


def slide_parts(names: Iterable[str], read: Callable[[str], Any]) -> list[str]:
    """The slides of a PowerPoint file in the order they are shown, which their file names do not give.

    ``read`` returns a part's XML, or None when the file lacks it. A slide that the presentation does not list was
    deleted. Without a usable list, the slides come in the order of their file names.
    """
    numbered = {name: int(m[1]) for name in names if (m := re.fullmatch(r"ppt/slides/slide(\d+)\.xml", name))}
    by_name = sorted(numbered, key=lambda name: numbered[name])
    presentation = read("ppt/presentation.xml")
    if presentation is None:
        return by_name
    listed = [el.get(_R_ID) or "" for el in presentation.iterfind(f"{_P}sldIdLst/{_P}sldId")]
    targets = relationship_targets(read("ppt/_rels/presentation.xml.rels"), "ppt/presentation.xml")
    present = set(names)
    shown = [target for target, _ in (targets.get(i, ("", False)) for i in listed) if target in present]
    return list(dict.fromkeys(shown)) if shown or not listed else by_name


class _OfficeParts:
    """The XML parts of an Office file, within a limit on how much is unpacked."""

    def __init__(self, archive: zipfile.ZipFile) -> None:
        self.archive = archive
        self.sizes = {i.filename: i.file_size for i in archive.infolist()}
        self.spent = 0

    def part(self, name: str):
        if name not in self.sizes:
            return None
        self.spent += self.sizes[name]
        if self.sizes[name] > _MAX_OFFICE_PART_BYTES or self.spent > _MAX_OFFICE_TOTAL_BYTES:
            raise ValueError("Office file is too large to inspect")
        return safe_fromstring(self.archive.read(name))

    def parts(self, pattern: str) -> list:
        return [self.part(n) for n in sorted(self.sizes) if re.fullmatch(pattern, n)]


def _office_title_check(meta: dict[str, str]) -> dict[str, str]:
    label = "Document Title (WCAG 2.4.2)"
    title = meta.get("title", "")
    if not title or is_placeholder_title(title):
        return _check("title", label, "fail", "No descriptive title is set in the file's properties.")
    return _check("title", label, "pass", f'Title is set ("{title[:80]}").')


def _office_language(meta: dict[str, str], styles, body, slides: list) -> str:
    """The file's language from its properties, else from the first text that names one."""
    language = meta.get("language", "")
    if not language:
        for tree in (styles, body):
            node = tree.find(f".//{_W}lang") if tree is not None else None
            if node is not None and node.get(f"{_W}val"):
                language = node.get(f"{_W}val")
                break
    if not language:
        for slide in slides:
            node = slide.find(f".//{_A}rPr[@lang]")
            if node is not None:
                language = node.get("lang")
                break
    return language


def _office_language_check(ext: str, language: str) -> dict[str, str]:
    label = "Document Language (WCAG 3.1.1)"
    if language:
        return _check("language", label, "pass", f'Language is set ("{language}").')
    return _check("language", label, "warn" if ext == ".xlsx" else "fail", "No language is set for the document.")


def _picture_descriptions(ext: str, picture_parts: list) -> list[str]:
    """One entry per picture, blank when it has no description."""
    described: list[str] = []
    for tree in picture_parts:
        if tree is None:
            continue
        for node in tree.iter():
            local = node.tag.rsplit("}", 1)[-1]
            # Word: wp:docPr. Excel and PowerPoint: the non-visual properties of a picture.
            if ext == ".docx" and local == "docPr":
                described.append(node.get("descr", ""))
            elif local in ("pic", "graphicFrame") and ext != ".docx":
                props = next((c for c in node.iter() if c.tag.endswith("}cNvPr")), None)
                if local == "pic" and props is not None:
                    described.append(props.get("descr", ""))
    return described


def _office_alt_text_checks(described: list[str]) -> list[dict[str, str]]:
    """No check at all for a file without pictures."""
    label = "Image Descriptions (WCAG 1.1.1)"
    missing = [d for d in described if is_placeholder_alt(d)]
    if missing:
        return [_check("alt_text", label, "fail", f"{len(missing)} of {len(described)} image(s) have no description.")]
    if described:
        return [_check("alt_text", label, "pass", f"All {len(described)} image(s) have a description.")]
    return []


def _word_heading_check(styles, body) -> dict[str, str]:
    heading_ids = set()
    for style in (styles if styles is not None else []):
        name = style.find(f"{_W}name")
        label = (name.get(f"{_W}val") if name is not None else "") or ""
        if label.lower().startswith("heading") or style.find(f".//{_W}outlineLvl") is not None:
            heading_ids.add(style.get(f"{_W}styleId"))
    paragraphs = [p for p in body.iter(f"{_W}p") if "".join(t.text or "" for t in p.iter(f"{_W}t")).strip()]
    headings = 0
    for para in paragraphs:
        style = para.find(f"{_W}pPr/{_W}pStyle")
        value = style.get(f"{_W}val") if style is not None else ""
        if value in heading_ids or str(value).startswith("Heading") or para.find(f"{_W}pPr/{_W}outlineLvl") is not None:
            headings += 1
    title = "Headings (WCAG 1.3.1)"
    if len(paragraphs) > 15 and not headings:
        return _check("headings", title, "fail", f"{len(paragraphs)} paragraphs and none uses a heading style.")
    return _check("headings", title, "pass", f"{headings} heading(s).")


def _word_table_checks(body) -> list[dict[str, str]]:
    headless = 0
    for table in body.iter(f"{_W}tbl"):
        rows = table.findall(f"{_W}tr")
        wide = max((len(r.findall(f"{_W}tc")) for r in rows), default=0)
        if len(rows) >= 2 and wide >= 2 and rows[0].find(f"{_W}trPr/{_W}tblHeader") is None:
            headless += 1
    if not headless:
        return []
    return [_check("table_headers", "Table Header Rows (WCAG 1.3.1)", "fail",
                   f'{headless} table(s) have no row marked "Repeat as header row".')]


def _slide_checks(slides: list) -> list[dict[str, str]]:
    checks: list[dict[str, str]] = []
    untitled = 0
    for slide in slides:
        if not any(
            ph.get("type") in ("title", "ctrTitle") for ph in slide.iter(f"{_P}ph")
        ):
            untitled += 1
    if untitled:
        checks.append(_check("headings", "Slide Titles (WCAG 1.3.1)", "fail", f"{untitled} slide(s) have no title."))
    headless = sum(
        1 for slide in slides for tbl in slide.iter(f"{_A}tbl")
        if len(tbl.findall(f"{_A}tr")) >= 2
        and (tbl.find(f"{_A}tblPr") is None or tbl.find(f"{_A}tblPr").get("firstRow") != "1")
    )
    if headless:
        checks.append(_check("table_headers", "Table Header Rows (WCAG 1.3.1)", "fail", f"{headless} table(s) have no header row."))
    return checks


def _office_checks(parts: _OfficeParts, ext: str) -> list[dict[str, str]]:
    core = parts.part("docProps/core.xml")
    meta = {child.tag.rsplit("}", 1)[-1]: (child.text or "").strip() for child in (core if core is not None else [])}
    checks = [_office_title_check(meta)]

    styles = parts.part("word/styles.xml") if ext == ".docx" else None
    body = parts.part("word/document.xml") if ext == ".docx" else None
    slides = [parts.part(n) for n in slide_parts(parts.sizes, parts.part)] if ext == ".pptx" else []
    checks.append(_office_language_check(ext, _office_language(meta, styles, body, slides)))

    picture_parts = (
        [body] if ext == ".docx" else slides if ext == ".pptx" else parts.parts(r"xl/drawings/drawing\d+\.xml")
    )
    checks += _office_alt_text_checks(_picture_descriptions(ext, picture_parts))

    if ext == ".docx":
        if body is None:
            raise ValueError("Not a Word document")
        checks.append(_word_heading_check(styles, body))
        checks += _word_table_checks(body)
    elif ext == ".pptx":
        checks += _slide_checks(slides)
    else:
        checks.append(_check("table_headers", "Table Header Rows (WCAG 1.3.1)", "warn",
                             "Check by hand that each sheet's data has a header row and a meaningful sheet name."))
    return checks


def check_office_compliance(raw: bytes, filename: str = "") -> dict[str, Any]:
    """Automatic checks for Word, Excel and PowerPoint files: title, language, headings, alt text, table headers."""
    ext = os.path.splitext(filename or "")[1].lower()
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            checks = _office_checks(_OfficeParts(archive), ext)
    except Exception:
        logger.warning("Unable to inspect Office document", exc_info=True)
        checks = [_check("read", "File Read", "fail", "The file could not be read and checked.")]

    fails = sum(1 for c in checks if c["status"] == "fail")
    warns = sum(1 for c in checks if c["status"] == "warn")
    points = sum(1.0 if c["status"] == "pass" else 0.5 if c["status"] == "warn" else 0.0 for c in checks)
    summary = NEEDS_REVIEW if not fails and not warns else ("Needs Attention" if not fails else "Non-Compliant")
    return _with_strict_result({
        "filename": filename,
        "page_count": 0,
        "is_tagged": not fails,
        "compliant": not fails,
        "summary": summary,
        "detail": _NEEDS_REVIEW_DETAIL if summary == NEEDS_REVIEW else "Automatic checks found problems.",
        "needs_human_review": True,
        "score": int(round(points / len(checks) * 100)) if checks else 0,
        "checks": checks,
    })


def _limit_resources(cpu_seconds: int, memory_bytes: int) -> None:
    # Imported here: only Unix has it.
    import resource

    for kind, value in ((resource.RLIMIT_CPU, cpu_seconds), (resource.RLIMIT_AS, memory_bytes)):
        # Not every platform enforces both; the caller's time limit always applies.
        with contextlib.suppress(OSError, ValueError):
            resource.setrlimit(kind, (value, value))


def main() -> int:
    """Read a file on stdin and print its report as JSON.

    Arguments: CPU seconds, memory bytes, kind ("pdf" or "office"), filename, note, expected title.
    """
    _limit_resources(int(sys.argv[1]), int(sys.argv[2]))
    # MuPDF reports damaged files on stdout, which carries the report
    fitz.TOOLS.mupdf_display_errors(False)
    fitz.TOOLS.mupdf_display_warnings(False)
    kind, filename, note, expected_title = sys.argv[3:7]
    data = sys.stdin.buffer.read(_MAX_INPUT_BYTES)
    result: dict[str, object]
    try:
        if kind == "office":
            result = {"report": check_office_compliance(data, filename)}
        else:
            result = {"report": inspect_pdf(data, filename, note, expected_title)}
    except UnreadablePdfError as exc:
        result = {"unreadable": str(exc)[:300]}
    sys.stdout.write(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
