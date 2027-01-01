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
import io
import json
import logging
import os
import re
import sys
import types
from typing import Any

import pymupdf as fitz
from pypdf import PdfReader

if not __package__:
    # check.py runs this file as a program. Name the folder of the application as a package, so that the files used
    # here load without it.
    _package = types.ModuleType("without_the_app")
    _package.__path__ = [os.path.dirname(os.path.dirname(os.path.abspath(__file__)))]
    sys.modules[_package.__name__] = _package
    __package__ = f"{_package.__name__}.pdf"

from ..text.words import counted
from .check_office import check_office_compliance
from .check_report import (
    STAND_IN_ALT_RE,
    check_result,
    is_placeholder_alt,
    is_placeholder_title,
    named_pages,
    score_report,
    with_strict_result,
)
from .check_tags import analyze_structure, resolve_object, table_needs_headers, untagged_pages
from .languages import is_language_tag
from .picture_pages import is_mostly_picture, is_picture_with_typing

logger = logging.getLogger("pdf_check_worker")

_MAX_INPUT_BYTES = 100 * 1024 * 1024  # the largest PDF any upload accepts


class UnreadablePdfError(ValueError):
    pass


_MAX_FORM_FIELDS = 5000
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
    rf"|\b(?P<m4>{_MONTH})\.?\s+(?P<d4>\d{{1,2}})(?:st|nd|rd|th)?,?\s+(?P<y4>(?:19|20)\d\d)"
    rf"|(?P<d5>\d{{1,2}})\s+(?P<m5>{_MONTH})\.?\s+(?P<y5>(?:19|20)\d\d))(?!\d)",
    re.IGNORECASE,
)
_MEETING_PAPER_RE = re.compile(r"\b(?:agenda|packet|minutes|meeting)\b", re.IGNORECASE)


def _title_dates(value: str) -> tuple[set[tuple[int, int, int]], str]:
    """The full dates in a title, and the title without them."""
    dates = set()
    for match in _TITLE_DATE_RE.finditer(value):
        year, month, day = next((match[f"y{n}"], match[f"m{n}"], match[f"d{n}"]) for n in "12345" if match[f"y{n}"])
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


def image_only_pages(pdf_bytes: bytes) -> tuple[list[int], int]:
    """1-based pages that are pictures with no real text, and how many pages have any text at all."""
    pictures: list[int] = []
    with_text = 0
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        for number, page in enumerate(doc, 1):
            text = (page.get_text("text") or "").strip()
            if text:
                with_text += 1
            if len(text) < 20 and (is_mostly_picture(page) or len(page.get_drawings()) > 200):
                pictures.append(number)
    return pictures, with_text


def barely_typed_pages(pdf_bytes: bytes) -> list[int]:
    """1-based pages that are almost all picture with only a few lines of text, as a stamped scan is."""
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        return [n for n, page in enumerate(doc, 1)
                if (chars := len((page.get_text("text") or "").strip())) >= 20 and is_picture_with_typing(page, chars)]


def recognised_pages(pdf_bytes: bytes) -> list[int]:
    """1-based pages that are pictures with text hidden behind them, as OCR leaves it, and at most a stamp typed on top."""
    found: list[int] = []
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        for number, page in enumerate(doc, 1):
            if not page.get_images() or not is_mostly_picture(page):
                continue
            hidden = visible = 0
            for span in page.get_texttrace():
                count = sum(1 for char in span["chars"] if not chr(char[0]).isspace())
                if span["type"] == 3:  # drawn invisibly
                    hidden += count
                else:
                    visible += count
            if hidden and (visible < 20 or is_picture_with_typing(page, visible)):
                found.append(number)
    return found


def _encrypted_report(filename: str, opens_without_password: bool) -> dict[str, Any]:
    detail = (
        "This PDF is locked against some changes, so it was not checked. A screen reader may still read it. "
        "Save a copy without the lock and check that." if opens_without_password else
        "This PDF is locked with a password, so it was not checked, and nobody can read it without the password. "
        "Save a copy without a password and check that."
    )
    return with_strict_result({
        "filename": filename or "document.pdf", "page_count": 0, "compliant": False,
        "summary": "Non-Compliant", "score": 0,
        "checks": [check_result("encryption", "Unencrypted / Assistive-Technology Access", "fail", detail)],
    })


def _title_checks(root: Any, meta: Any, filename: str, expected_title: str) -> list[dict[str, str]]:
    """Document Title + DisplayDocTitle (WCAG 2.4.2)."""
    raw_title = getattr(meta, "title", None)
    title = raw_title.strip() if isinstance(raw_title, str) else ""  # not a null or a number
    vp = resolve_object(root.get("/ViewerPreferences"))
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
    checks = [check_result("title", "Document Title & Window Title (WCAG 2.4.2)", status, detail)]

    # A record still called by its file name says nothing about what its title should be
    if title and expected_title and not is_placeholder_title(expected_title) and titles_disagree(title, expected_title):
        checks.append(check_result(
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
    if lang and not is_language_tag(lang):
        return check_result("language", label, "fail", f'"{lang}" is not a language code. Screen readers need one such as en-US.')
    if lang:
        return check_result("language", label, "pass", f'Document language tag is set ("{lang}").')
    return check_result("language", label, "fail", "Missing /Lang tag on PDF catalog. Screen readers need a primary language (e.g. en-US).")


def _tagged_check(is_marked: bool, has_struct: bool, context_note: str) -> dict[str, str]:
    """Tagged PDF & Reading Structure (WCAG 1.3.1 / PDF/UA)."""
    label = "Tagged PDF & Reading Order Structure (WCAG 1.3.1)"
    if is_marked and has_struct:
        return check_result("tagged", label, "pass", "PDF is marked as Tagged and includes a StructTreeRoot tag hierarchy.")
    if is_marked or has_struct:
        missing = "/StructTreeRoot" if is_marked else "/MarkInfo << /Marked true >>"
        return check_result(
            "tagged", label, "fail",
            f"Partial tag metadata found (missing {missing}); PDF is not reliably tagged for screen readers. Export with full Tagged PDF / accessibility tags enabled.",
        )
    detail = (
        "PDF is untagged (no MarkInfo/StructTreeRoot). Without tags, screen readers cannot reliably "
        "navigate headings, lists, or tables. Re-export from Word/InDesign/Acrobat with 'Tagged PDF' enabled."
    )
    if context_note:
        detail = f"{detail} {context_note}"
    return check_result("tagged", label, "fail", detail)


def _text_check(pdf_bytes: bytes, page_count: int, barely_typed: list[int]) -> dict[str, str]:
    """Selectable text on every page (WCAG 1.1.1 / 1.4.5). Fills in ``barely_typed``."""
    label = "Selectable Text / OCR (WCAG 1.4.5)"
    try:
        pictures, with_text = image_only_pages(pdf_bytes)
        recognised = recognised_pages(pdf_bytes)
        barely_typed += barely_typed_pages(pdf_bytes)
        stamped = [n for n in barely_typed if n not in recognised]
    except Exception:
        logger.warning("Unable to read PDF page text", exc_info=True)
        pictures, with_text, recognised, stamped = [], -1, [], []
    if page_count == 0:
        return check_result("text", label, "fail", "PDF contains 0 pages.")
    if with_text < 0:
        return check_result("text", label, "fail", "The page text could not be read.")
    if pictures:
        return check_result("text", label, "fail", f"{named_pages(pictures, 'is a picture', 'are pictures', word='Page')} with no selectable text.")
    if not with_text:
        return check_result("text", label, "fail", "No selectable text found on any page.")
    if recognised or stamped:
        found = []
        if recognised:
            found.append(f"{named_pages(recognised, 'is a picture', 'are pictures', word='Page')} with text added by OCR, "
                         "which can be wrong or leave words out. Compare names, amounts and dates with the picture.")
        if stamped:
            found.append(f"{named_pages(stamped, 'is', 'are', word='Page')} almost all picture, with very little text. "
                         "If a page is a scan, a screen reader cannot read its words until OCR adds them.")
        return check_result("text", label, "warn", " ".join(found))
    return check_result("text", label, "pass", "Checked the one page; it is not an image without text." if page_count == 1 else f"Checked all {page_count} pages; none is an image without text.")


def _tag_tree_checks(reader: PdfReader, page_count: int, pdf_bytes: bytes) -> list[dict[str, str]]:
    """Tag tree content, figures, tables and headings."""
    try:
        structure = analyze_structure(reader)
        loose, complete = untagged_pages(reader, structure, pdf_bytes)
    except Exception:
        logger.warning("Unable to inspect the tag tree", exc_info=True)
        return [check_result("tag_content", "Tagged Content (WCAG 1.3.1)", "fail", "The tag tree is damaged and could not be read.")]

    checks = [_tag_content_check(structure, loose, complete)]
    checks += _alt_text_checks(structure["figures"])
    checks += _table_header_checks(structure["tables"])
    if page_count > 1 and not structure["headings"]:
        checks.append(check_result(
            "headings", "Headings (WCAG 1.3.1)", "fail" if page_count > 4 else "warn",
            f"A {page_count}-page document with no tagged headings.",
        ))
    return checks


def _tag_content_check(structure: dict[str, Any], loose: list[int], complete: bool) -> dict[str, str]:
    label = "Tagged Content (WCAG 1.3.1, 1.3.2)"
    if not structure["content_refs"]:
        return check_result("tag_content", label, "fail", "The tag tree is empty: no page content is tagged.")
    if loose:
        return check_result("tag_content", label, "fail", f"{named_pages(loose, 'has', 'have', word='Page')} text or images outside the tags.")
    if not complete:
        return check_result("tag_content", label, "warn", "The document is too large to check every page for untagged content.")
    return check_result("tag_content", label, "pass", "Page text and images are inside tags or marked as decoration.")


def _alt_text_checks(figures: list[dict[str, Any]]) -> list[dict[str, str]]:
    """No check at all for a document without figures."""
    missing = [f for f in figures if f["alt"] is None or not f["alt"].strip(".\u2026 ") or STAND_IN_ALT_RE.fullmatch(f["alt"])]
    vague = [f for f in figures if f not in missing and is_placeholder_alt(f["alt"])]
    label = "Image Descriptions (WCAG 1.1.1)"
    if missing:
        where = [f["page"] for f in missing if f["page"]]
        return [check_result("alt_text", label, "fail",
            f"{len(missing)} of {counted(len(figures), 'image has', 'images have')} no description"
            + (f" ({named_pages(where)})." if where else "."))]
    if vague:
        return [check_result("alt_text", label, "warn",
            f'{counted(len(vague), "image description is a placeholder", "image descriptions are placeholders")} such as "{vague[0]["alt"][:40]}".')]
    passed = f"Every tagged image has a description. Images: {len(figures)}. Check that each is accurate."
    return [check_result("alt_text", label, "pass", passed)] if figures else []


def _table_header_checks(tables: list[dict[str, Any]]) -> list[dict[str, str]]:
    """No check at all for a document without tables."""
    headless = [t for t in tables if not t["headers"]]
    serious = [t for t in headless if table_needs_headers(t)]
    label = "Table Header Cells (WCAG 1.3.1)"
    if serious:
        where = [t["page"] for t in serious if t["page"]]
        return [check_result("table_headers", label, "fail",
            f"{counted(len(serious), 'table has', 'tables have')} no header cells" + (f" ({named_pages(where)})." if where else "."))]
    if headless:
        return [check_result("table_headers", label, "warn",
            f"{counted(len(headless), 'small table has', 'small tables have')} no header cells. Confirm that this is used only for layout.")]
    if tables:
        return [check_result("table_headers", label, "pass", "Tagged tables have header cells.")]
    return []


def _bookmarks_check(root: Any, page_count: int) -> dict[str, str]:
    """Navigation Bookmarks for Multi-Page PDFs (WCAG 2.4.5)."""
    label = "Navigation Bookmarks (WCAG 2.4.5)"
    has_outlines = "/Outlines" in root
    if page_count <= 1 or has_outlines:
        return check_result(
            "bookmarks", label, "pass",
            "Single-page document." if page_count <= 1 else "Document includes PDF outlines/bookmarks for navigation.",
        )
    return check_result(
        "bookmarks", label, "warn",
        f"Multi-page PDF ({page_count} pages) has no /Outlines bookmarks; adding heading bookmarks helps keyboard/screen-reader navigation.",
    )


def _form_label_checks(root: Any) -> list[dict[str, str]]:
    """Form Field Labels if AcroForm present (WCAG 4.1.2), however deep in groups the fields are."""
    acro = resolve_object(root.get("/AcroForm"))
    if not (isinstance(acro, dict) and acro.get("/Fields")):
        return []
    missing_tu = 0
    seen: set[int] = set()
    stack = list(resolve_object(acro.get("/Fields")) or [])
    while stack and len(seen) < _MAX_FORM_FIELDS:
        ref = stack.pop()
        key, field = getattr(ref, "idnum", None) or id(ref), resolve_object(ref)
        if key in seen or not isinstance(field, dict):
            continue
        seen.add(key)
        # Named fields under it make it a group. Unnamed boxes are places where this one field is drawn.
        if kids := [k for k in resolve_object(field.get("/Kids")) or [] if "/T" in (resolve_object(k) or {})]:
            stack.extend(kids)
        elif not str(field.get("/TU") or "").strip():
            missing_tu += 1
    label = "Interactive Form Field Tooltips (WCAG 4.1.2)"
    if missing_tu:
        return [check_result("forms", label, "fail", f"{counted(missing_tu, 'PDF form field is', 'PDF form fields are')} missing accessible /TU tooltip labels.")]
    status, detail = ("warn", "There are too many form fields to check every one.") if stack else ("pass", "All PDF form fields include accessible /TU tooltips.")
    return [check_result("forms", label, status, detail)]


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

    root = resolve_object(reader.trailer.get("/Root")) or {}
    meta: dict = reader.metadata or {}
    page_count = len(reader.pages)

    checks = _title_checks(root, meta, filename, expected_title)
    checks.append(_language_check(root))
    mark_info = resolve_object(root.get("/MarkInfo"))
    is_marked = bool(isinstance(mark_info, dict) and mark_info.get("/Marked"))
    has_struct = "/StructTreeRoot" in root
    checks.append(_tagged_check(is_marked, has_struct, context_note))
    barely_typed: list[int] = []
    checks.append(_text_check(pdf_bytes, page_count, barely_typed))
    if is_marked and has_struct:
        checks += _tag_tree_checks(reader, page_count, pdf_bytes)
    checks.append(_bookmarks_check(root, page_count))
    checks += _form_label_checks(root)
    # Only OCR can tell whether these are scans, and it is too slow to run in every check
    return {**score_report(filename, page_count, bool(is_marked and has_struct), checks), "barely_typed_pages": barely_typed}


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
