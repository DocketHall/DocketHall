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

"""What has been read from one PDF: the text of its pages, and what OCR did or could not do."""
from __future__ import annotations

from .check_report import format_page_list
from .check_report import named_pages


class Extraction:
    """What has been read from one document so far."""

    def __init__(self) -> None:
        self.pages_text: list[str] = []
        self.line_styles: dict[str, dict] = {}
        self.toc: list[list] = []
        self.warnings: list[str] = []
        self.body_font_size = 11.0
        self.used_ocr = False
        self.ocr_pages: list[int] = []
        self.ocr_reasons: set[str] = set()
        self.unread_pages: list[int] = []
        self.stamped: set[int] = set()  # pages with a little typed text that may or may not be scans
        self.scan_pages: list[int] = []  # those of them that are
        self.added_to_pages: list[int] = []  # pages that kept their typed text and gained more
        self.ocr_words: dict[int, list[dict]] = {}
        self.low_confidence: list[int] = []
        self.unsure_words: dict[int, list[str]] = {}
        self.notes: list[str] = []  # also in warnings; a repair shows these to the person who asked for it

    def note(self, message: str) -> None:
        self.notes.append(message)
        self.warnings.append(message)

    def note_unread(self, pages: list[int], reason: str) -> None:
        if maybe := [n for n in pages if n in self.stamped]:
            self.note(f"Any words in the picture on {named_pages(maybe)} were not read: {reason}")
        if pages := [n for n in pages if n not in self.stamped]:
            self.unread_pages.extend(pages)
            label = "Page" if len(pages) == 1 else "Pages"
            self.warnings.append(f"{label} {format_page_list(pages)} could not be read: {reason}")

    def result(self) -> dict:
        return {
            "pages_text": self.pages_text,
            "page_count": len(self.pages_text),
            "toc": self.toc,
            "line_styles": self.line_styles,
            "body_font_size": self.body_font_size,
            "used_ocr": self.used_ocr,
            "ocr_pages": self.ocr_pages,
            "ocr_reason": ", ".join(sorted(self.ocr_reasons)) if self.ocr_reasons else "",
            "unread_pages": sorted(set(self.unread_pages)),
            "stamped_pages": sorted(self.stamped),
            "scan_pages": sorted(self.scan_pages),
            "added_to_pages": sorted(self.added_to_pages),
            "warnings": self.warnings,
            "ocr_words": self.ocr_words,
            "low_confidence_pages": sorted({*self.low_confidence, *self.unsure_words}),
            "unsure_words": self.unsure_words,
            "notes": self.notes,
        }
