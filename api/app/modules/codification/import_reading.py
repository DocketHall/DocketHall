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

"""Bulk import, step 1: read chapters and sections from PDFs, zip files and addresses, and show what was found."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
import hashlib
import json
import logging
import os
from urllib.parse import unquote, urlparse

from fastapi import HTTPException

from ...storage import CODE_PDF
from .parser import parse_code_pdf
from .schema import MAX_ZIP_UNCOMPRESSED_BYTES, _SAFE_FILENAME_RE
from .url_discovery import fetch_public_pdf_bytes, unpack_pdf_zip

logger = logging.getLogger(__name__)

MAX_IMPORT_FILES = 50

# (name to show, name to store it under, contents)
PdfFile = tuple[str, str, bytes]


@dataclass
class ReadDocuments:
    """What was read. With a ``target`` chapter, every section goes in it."""

    target: dict | None = None
    chapters: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    failed: list[dict] = field(default_factory=list)
    files_processed: int = 0
    ocr_files: int = 0
    ocr_pages: int = 0
    # Name and contents of each PDF that is one section, by the ``source_ref`` of that section
    pdf_by_ref: dict[str, tuple[str, bytes]] = field(default_factory=dict)
    _by_key: dict[str, dict] = field(default_factory=dict)

    def add(
        self,
        parsed: dict,
        source_label: str,
        raw_bytes: bytes | None = None,
        safe_fname: str = "",
        source_pdf_url: str = "",
        fallback_title: str = "",
    ) -> None:
        """Add what ``parse_code_pdf`` found in one file, joining chapters that have the same prefix."""
        self.files_processed += 1
        if parsed.get("used_ocr"):
            self.ocr_files += 1
            self.ocr_pages += len(parsed.get("ocr_pages") or [])
        self.warnings.extend([*parsed["number_warnings"], *parsed["warnings"]])
        is_single = parsed.get("kind") == "section"
        source_ref = ""
        if is_single and raw_bytes is not None:
            # A content hash still identifies the file after a section is renumbered in the preview
            source_ref = hashlib.sha256(raw_bytes).hexdigest()
            self.pdf_by_ref[source_ref] = (safe_fname or "section.pdf", raw_bytes)
        for ch in parsed.get("chapters", []):
            ch_prefix = self.target["code_prefix"] if self.target else ch["code_prefix"]
            ch_title = self.target["title"] if self.target else ch["title"]
            ch_key = ch_prefix.lower()
            bucket_chap = self._by_key.get(ch_key)
            if not bucket_chap:
                bucket_chap = {"code_prefix": ch_prefix, "title": ch_title, "sections": []}
                self._by_key[ch_key] = bucket_chap
                self.chapters.append(bucket_chap)
            for sec in ch.get("sections", []):
                sec_title = sec.get("title") or ""
                if fallback_title and (not sec_title or sec_title.startswith(("Section ", "Untitled"))):
                    sec_title = fallback_title
                sec_copy = {**sec, "title": sec_title, "source_filename": source_label}
                if source_pdf_url:
                    sec_copy["source_pdf_url"] = source_pdf_url
                if source_ref:
                    sec_copy["source_ref"] = source_ref
                if is_single and parsed.get("unread_pages"):
                    sec_copy["text_incomplete"] = True
                bucket_chap["sections"].append(sec_copy)


def _is_zip(label: str, raw: bytes) -> bool:
    """A Word or Excel file is a zip inside too, so contents count only when the name has no ending."""
    return label.lower().endswith(".zip") or ("." not in label and raw.startswith(b"PK\x03\x04"))


def _unusable(label: str, raw: bytes) -> str:
    if not raw.startswith(b"%PDF-") and not label.lower().endswith(".pdf"):
        return "only PDF files can be imported"
    if len(raw) > CODE_PDF.max_bytes:
        return CODE_PDF.too_large
    return "" if raw.startswith(b"%PDF-") else "not a valid PDF"


def unpacked_pdfs(uploads: Iterable[PdfFile], warnings: list[str]) -> list[PdfFile]:
    """The PDFs among the uploaded files and inside the zip files, within the limits. ``warnings`` says what was left out."""
    pdfs: list[PdfFile] = []
    total_bytes = 0

    def over_limit(size: int) -> str:
        if len(pdfs) >= MAX_IMPORT_FILES:
            return f"exceeds {MAX_IMPORT_FILES}-file import limit"
        if total_bytes + size > MAX_ZIP_UNCOMPRESSED_BYTES:
            return "exceeds cumulative import size limit"
        return ""

    for label, safe_fname, raw in uploads:
        if _is_zip(label, raw):
            for inner_name, inner_bytes in unpack_pdf_zip(raw, label, warnings):
                if problem := over_limit(len(inner_bytes)):
                    warnings.append(f"{inner_name}: skipped ({problem})")
                    continue
                total_bytes += len(inner_bytes)
                pdfs.append((inner_name, _SAFE_FILENAME_RE.sub("_", inner_name) or "section.pdf", inner_bytes))
            continue
        if problem := _unusable(label, raw) or over_limit(len(raw)):
            warnings.append(f"{label}: skipped ({problem})")
            continue
        total_bytes += len(raw)
        pdfs.append((label, safe_fname, raw))
    return pdfs


def use_reviewed_tree(read: ReadDocuments, pdfs: list[PdfFile], tree_json: str | bytes) -> None:
    """Take the chapters staff already reviewed, so the files only supply the PDFs to attach."""
    try:
        chapters = json.loads(tree_json)
        if not isinstance(chapters, list):
            raise ValueError("override tree must be a JSON array")
        read.chapters = chapters_with_sections(chapters)
    except Exception as exc:
        logger.warning("Invalid override tree payload during bulk PDF import", exc_info=True)
        raise HTTPException(status_code=400, detail="Invalid override_tree_json") from exc
    read.files_processed = len(pdfs)
    read.pdf_by_ref = {hashlib.sha256(raw).hexdigest(): (safe_fname, raw) for _, safe_fname, raw in pdfs}


def chapters_with_sections(chapters: list) -> list[dict]:
    return [ch for ch in chapters if isinstance(ch, dict) and isinstance(ch.get("sections"), list)]


def read_files(read: ReadDocuments, pdfs: list[PdfFile], split_children: bool, enable_ocr: bool) -> None:
    for label, safe_fname, raw in pdfs:
        try:
            parsed = parse_code_pdf(raw, label, split_children, enable_ocr)
        except ValueError as exc:
            read.failed.append({"filename": label, "error": str(exc)})
            continue
        except Exception:
            logger.warning("Failed parsing codification PDF %s", label, exc_info=True)
            read.failed.append({"filename": label, "error": "Could not read this PDF. The file may be damaged."})
            continue
        read.add(parsed, label, raw_bytes=raw, safe_fname=safe_fname)


def read_url(read: ReadDocuments, url: str, title: str, split_children: bool, enable_ocr: bool) -> None:
    """Fetch and read the PDF at ``url``. ``title`` is for a section that has none."""
    fname = unquote(os.path.basename(urlparse(url).path)) or "document.pdf"
    try:
        raw = fetch_public_pdf_bytes(url)
        parsed = parse_code_pdf(raw, fname, split_children=split_children, enable_ocr=enable_ocr)
        read.add(parsed, fname, source_pdf_url=url, fallback_title=title)
    except ValueError as exc:
        read.failed.append({"url": url, "filename": fname, "error": str(exc)})
    except Exception:
        logger.warning("Failed importing codification PDF URL %s", url, exc_info=True)
        read.failed.append({"url": url, "filename": fname, "error": "Failed to fetch or parse PDF"})


def _preview_nodes(nodes: list[dict]) -> tuple[list[dict], int]:
    out = []
    count = 0
    for s in nodes:
        kids, k_cnt = _preview_nodes(s.get("children") or [])
        count += 1 + k_cnt
        item = {
            "section_number": s.get("section_number", ""),
            "node_type": s.get("node_type", "section"),
            "article": s.get("article", ""),
            "title": s.get("title", ""),
            "summary": s.get("summary", ""),
            "body": s.get("body", ""),
            "ordinance_ref": s.get("ordinance_ref", ""),
            "effective_date": s.get("effective_date", ""),
            "subsection_count": s.get("subsection_count", 0),
            "body_length": len(s.get("body") or ""),
            "body_preview": (s.get("body") or "")[:360],
            "source_filename": s.get("source_filename", ""),
            "children": kids,
        }
        for key in ("source_pdf_url", "source_ref", "text_incomplete"):
            if s.get(key):
                item[key] = s[key]
        out.append(item)
    return (out, count)


def preview(read: ReadDocuments) -> dict:
    """What an import would save, for staff to review first."""
    preview_chapters = []
    total_nodes = 0
    for ch in read.chapters:
        p_secs, n_cnt = _preview_nodes(ch.get("sections") or [])
        total_nodes += n_cnt
        preview_chapters.append({
            "code_prefix": ch["code_prefix"],
            "title": ch["title"],
            "sections": p_secs,
        })
    return {
        "mode": "preview",
        "files_processed": read.files_processed,
        "total_sections": len([s for ch in preview_chapters for s in ch["sections"]]),
        "total_nodes": total_nodes,
        "ocr_files": read.ocr_files,
        "ocr_pages": read.ocr_pages,
        "chapters": preview_chapters,
        "warnings": read.warnings,
        "failed": read.failed,
    }
