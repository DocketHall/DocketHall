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

"""Parse a code PDF, a single section or a whole book, into a tree of chapters and sections."""
from __future__ import annotations

import hashlib
import re

from ....pdf.ocr import extract_pdf_document
from .book_builder import _detect_multi_section_book
from .first_heading import read_first_heading
from .ocr_and_clean import (
    _ARTICLE_LINE_RE,
    chapter_prefix_for_section,
    clean_pdf_pages,
    count_subsections,
    extract_ordinance_metadata,
    infer_section_info_from_filename,
    smart_title,
)
from .section_splitter import split_section_body_into_children

_NO_TEXT_NEEDED_RE = re.compile(r"\b(?:reserved|repealed)\b", re.IGNORECASE)


def _numbers_without_text(sections: list[dict]) -> list[str]:
    """The sections, at any level, that have a heading and nothing under it. A reserved or repealed one needs no text."""
    numbers: list[str] = []
    for section in sections:
        if section["children"]:
            numbers += _numbers_without_text(section["children"])
        elif not section["body"].strip() and not _NO_TEXT_NEEDED_RE.search(section["title"]):
            numbers.append(section["section_number"])
    return numbers


def _empty_section_warnings(label: str, chapters: list[dict]) -> list[str]:
    numbers = [n for ch in chapters for n in _numbers_without_text(ch["sections"])]
    if not numbers:
        return []
    names = ", ".join(numbers[:20]) + (f" and {len(numbers) - 20} more" if len(numbers) > 20 else "")
    return [f"{label}: no text was found under the heading of {names}. Compare with the PDF and add the text."]


def _placeholder_section_number(raw_bytes: bytes) -> str:
    """Number for a PDF that shows none: distinct per document, and the same when that document is re-imported."""
    return f"Unnumbered {hashlib.sha256(raw_bytes).hexdigest()[:8]}"


def _parsed(doc_info: dict, kind: str, scheme: str, chapters: list[dict], warnings: list[str], number_warnings: list[str]) -> dict:
    """`number_warnings` are about the number a new section gets, so they are not for a file added to one that has its number."""
    return {
        "kind": kind,
        "pages": doc_info["page_count"],
        "used_ocr": doc_info["used_ocr"],
        "ocr_pages": doc_info["ocr_pages"],
        "ocr_reason": doc_info["ocr_reason"],
        "unread_pages": list(doc_info.get("unread_pages") or []),
        "pages_text": doc_info["pages_text"],
        "detected_scheme": scheme,
        "chapters": chapters,
        "warnings": warnings,
        "number_warnings": number_warnings,
    }


def _no_number_warning(label: str) -> str:
    return f"{label}: no section number was found, so a placeholder number was assigned. Please set the correct number."


def _chapter(prefix: str, title: str, section: dict) -> dict:
    return {"code_prefix": prefix, "title": title or f"Chapter {prefix}", "sections": [section]}


def _section(number: str, node_type: str, article: str, title: str, body: str, meta: dict, children: list[dict]) -> dict:
    return {
        "section_number": number,
        "node_type": node_type,
        "article": article,
        "title": title,
        "summary": "",
        "body": body,
        "ordinance_ref": meta["ordinance_ref"],
        "effective_date": meta["effective_date"],
        "subsection_count": len(children) if children else count_subsections(body),
        "children": children,
    }


def _textless_document(raw_bytes: bytes, filename: str, doc_info: dict, warnings: list[str]) -> dict:
    """A PDF with no text to read: one empty section, named from the file."""
    label = filename or "PDF"
    warnings.append(f"{label}: no selectable text extracted (scanned image PDF — enable OCR or view original PDF).")
    info = infer_section_info_from_filename(filename)
    number_warnings = [] if info["section_number"] else [_no_number_warning(label)]
    section = _section(
        info["section_number"] or _placeholder_section_number(raw_bytes), "section", "",
        info["title"] or "Untitled Section", "", {"ordinance_ref": "", "effective_date": ""}, [],
    )
    return _parsed(doc_info, "section", "", [_chapter(info["chapter_prefix"], info["chapter_title"], section)], warnings, number_warnings)


def _article_label(paragraphs: list[str]) -> str:
    """The article named by the first paragraph, if it names one."""
    if not paragraphs or not (am := _ARTICLE_LINE_RE.match(paragraphs[0])):
        return ""
    art_name = smart_title(am.group(3) or "")
    name = f"{am.group(1).title()} {am.group(2).strip()}"
    return f"{name} — {art_name}" if art_name else name


def _metadata(body: str, filename: str, children: list[dict]) -> dict[str, str]:
    """The body's ordinance and date, or else the last one found among the sections inside it."""
    meta = extract_ordinance_metadata(body, filename)
    for key in ("ordinance_ref", "effective_date"):
        found = [c[key] for c in children if c.get(key)]
        if not meta[key] and found:
            meta[key] = found[-1]
    return meta


def _single_section(
    raw_bytes: bytes, filename: str, doc_info: dict, paragraphs: list[str], split_children: bool, warnings: list[str]
) -> dict:
    """A PDF of one section or one series of sections."""
    label = filename or "PDF"
    info = infer_section_info_from_filename(filename)
    sec_num, sec_title, paragraphs = read_first_heading(paragraphs, info["section_number"], info["title"], doc_info["pages_text"])
    file_number = info["section_number"]
    renumbered = bool(file_number) and sec_num.lower() != file_number.lower()
    number_warnings: list[str] = []
    if renumbered:
        number_warnings.append(f"{label}: numbered {sec_num} from its heading, not {file_number} from the file name. Check the number.")
    article = _article_label(paragraphs)

    body = "\n\n".join(paragraphs).strip()
    if not sec_num:
        sec_num = _placeholder_section_number(raw_bytes)
        sec_title = sec_title or "Untitled Section"
        number_warnings.append(_no_number_warning(label))
    sec_title = sec_title or f"Section {sec_num}"
    ch_prefix = info["chapter_prefix"] if info["chapter_prefix"] != "General" and not renumbered else chapter_prefix_for_section(sec_num)

    children: list[dict] = []
    detected_scheme = ""
    node_type = "section"
    parent_body = body

    if split_children and body:
        preamble, split_kids, scheme = split_section_body_into_children(
            body,
            parent_number=sec_num,
            line_meta=doc_info.get("line_styles"),
        )
        if len(split_kids) >= 2:
            parent_body = preamble
            children = split_kids
            detected_scheme = scheme
            node_type = "series"

    meta = _metadata(body, filename, children)
    section = _section(sec_num, node_type, article, sec_title, parent_body, meta, children)
    chapters = [_chapter(ch_prefix, info["chapter_title"], section)]
    warnings += _empty_section_warnings(label, chapters)
    return _parsed(doc_info, "section", detected_scheme, chapters, warnings, number_warnings)


def parse_code_pdf(
    raw_bytes: bytes,
    filename: str = "",
    split_children: bool = True,
    enable_ocr: bool = True,
) -> dict:
    """Parse a PDF (single section OR multi-chapter Code book) into a recursive chapters & sections tree."""
    doc_info = extract_pdf_document(raw_bytes, enable_ocr=enable_ocr)
    pages_text = doc_info["pages_text"]
    label = filename or "PDF"
    warnings: list[str] = [f"{label}: {w}" for w in doc_info["warnings"]]

    if not any(p.strip() for p in pages_text):
        return _textless_document(raw_bytes, filename, doc_info, warnings)

    cleaned = clean_pdf_pages(pages_text)
    paragraphs = [p for p in cleaned.split("\n\n") if p.strip()]

    book_chapters = _detect_multi_section_book(paragraphs, filename=filename, warnings=warnings)
    if book_chapters:
        warnings += _empty_section_warnings(label, book_chapters)
        return _parsed(doc_info, "book", "book", book_chapters, warnings, [])
    return _single_section(raw_bytes, filename, doc_info, paragraphs, split_children, warnings)
