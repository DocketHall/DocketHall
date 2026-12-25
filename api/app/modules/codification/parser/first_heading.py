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

"""The heading a document opens with: its number, its title, and the text that was joined to it."""
from __future__ import annotations

import re

from .ocr_and_clean import (
    _CAPS_INLINE_HEAD_RE,
    _CAPS_ONLY_HEAD_RE,
    _CHAPTER_LINE_RE,
    _MINOR_TITLE_WORDS,
    _PREFIXED_SEC_LINE_RE,
    _PUNCT_HEAD_RE,
    _TOP_SEC_TITLE_RE,
    smart_title,
)

_MAX_TITLE_LINE_CHARS = 95
_MAX_HEADING_CHARS = 300


def split_heading_and_body(rest: str) -> tuple[str, str]:
    """Extract clean title and inline body remainder from a section header's rest text."""
    r = (rest or "").strip()
    if not r:
        return ("", "")

    hm = _CAPS_INLINE_HEAD_RE.match(r)
    if hm:
        return (smart_title(hm.group(1)), (hm.group(2) or "").strip())

    hm = _PUNCT_HEAD_RE.match(r)
    if hm:
        return (smart_title(hm.group(1)), (hm.group(2) or "").strip())

    hm = _CAPS_ONLY_HEAD_RE.match(r)
    if hm:
        return (smart_title(hm.group(1)), "")

    if len(r) <= 95:
        return (smart_title(r.rstrip(".:")), "")

    parts = re.split(r"(?<=[.:])\s+", r, maxsplit=1)
    if parts and len(parts[0]) <= 105:
        return (smart_title(parts[0].rstrip(".:")), parts[1].strip() if len(parts) > 1 else "")

    return (smart_title(r[:80].rstrip(".:")), r)


def _heading_goes_on(title: str, next_line: str) -> bool:
    """True when a heading is too long for one line and ``next_line`` holds more of it."""
    if not title or title.endswith((",", "-", "–", "—", "&")):
        return True
    if title.endswith((".", ":")):
        return False
    return (
        next_line[0].islower()
        or title.split()[-1].lower() in _MINOR_TITLE_WORDS
        or (title.isupper() and next_line.isupper())
    )


def _end_of_heading(paragraph: str, start: int, pages_text: list[str]) -> int | None:
    """Where the lines of the page say the heading ends. ``start`` is where its title begins."""
    lines = [line for page in pages_text for raw in page.splitlines() if (line := " ".join(raw.split()))]
    first = next((i for i, line in enumerate(lines) if len(line) >= start - 1 and paragraph.startswith(line)), None)
    if first is None:
        return None
    end = len(lines[first])
    for line in lines[first + 1:]:
        if end - start > _MAX_HEADING_CHARS:
            break  # far too long for a title, and each line would read it all again
        if not paragraph.startswith(line, end + 1) or not _heading_goes_on(paragraph[start:end].strip(), line):
            break
        end += 1 + len(line)
    return end


def _title_and_text(paragraph: str, start: int, pages_text: list[str]) -> tuple[str, str]:
    """Split a paragraph whose title begins at ``start``. Whatever is not the title is in the text."""
    rest = paragraph[start:].strip()
    if not rest or rest[0].islower():
        return "", rest
    end = _end_of_heading(paragraph, start, pages_text)
    title = paragraph[start:end].strip() if end is not None else ""
    text = paragraph[end:].strip() if end is not None else ""
    punctuated = _PUNCT_HEAD_RE.match(title)
    if title and text and not _CAPS_INLINE_HEAD_RE.match(title) and not (punctuated and punctuated.group(2)):
        return (smart_title(title.rstrip(".:")), text) if len(title) <= _MAX_TITLE_LINE_CHARS else ("", rest)
    title, text = split_heading_and_body(rest)
    return ("", rest) if text == rest else (title, text)


def _without_heading(paragraphs: list[str], text: str) -> list[str]:
    return [text, *paragraphs[1:]] if text else paragraphs[1:]


def _section_heading(paragraph: str, number: str) -> tuple[str, int] | None:
    """The number of a section heading and where its title begins. With ``number``, only that section's heading."""
    m = _TOP_SEC_TITLE_RE.match(paragraph) or _PREFIXED_SEC_LINE_RE.match(paragraph)
    if m and (not number or m.group(1).lower() == number.lower()):
        return m.group(1).strip(), m.start(2)
    if number and (m := re.match(rf"(?i:{re.escape(number)})\s*[-–—.:]?\s+(?=[A-Z])", paragraph)):
        return number, m.end()
    return None


def _number_in_document(paragraphs: list[str], file_number: str) -> str:
    """The number of the document's one clear section heading, where the file name gives another. Otherwise ``file_number``."""
    m = _PREFIXED_SEC_LINE_RE.match(paragraphs[0]) if paragraphs else None
    if not m or not m.group(2)[:1].isupper():
        return file_number  # no heading, or a sentence that mentions a section
    number = m.group(1).strip()
    part_of_file = number.lower().startswith((f"{file_number.lower()}.", f"{file_number.lower()}-"))
    return file_number if part_of_file or _has_other_sections(paragraphs[1:], number) else number


def _has_other_sections(paragraphs: list[str], number: str) -> bool:
    """True when a later heading is not for a part of section ``number``, so the first title is not the document's."""
    for paragraph in paragraphs:
        m = _PREFIXED_SEC_LINE_RE.match(paragraph)
        if m and not m.group(2)[:1].islower() and not m.group(1).lower().startswith((f"{number.lower()}.", f"{number.lower()}-")):
            return True
    return False


def read_first_heading(
    paragraphs: list[str], file_number: str, file_title: str, pages_text: list[str]
) -> tuple[str, str, list[str]]:
    """The section's number and title, and the paragraphs without the heading they came from.

    What the document says comes before the file name. Its number does only when it has one clear section heading,
    because a document can open with the heading of one of its parts.
    """
    if not paragraphs:
        return file_number, file_title, paragraphs
    chapter_title = ""
    if chapter := _CHAPTER_LINE_RE.match(paragraphs[0]):
        if chapter.group(2):
            chapter_title, text = _title_and_text(paragraphs[0], chapter.start(2), pages_text)
        else:
            text = ""
        paragraphs = _without_heading(paragraphs, text)
        if not file_number:
            return chapter.group(1).strip(), chapter_title or file_title, paragraphs
    fallback = file_title or chapter_title
    if file_number:
        file_number = _number_in_document(paragraphs, file_number)
    heading = _section_heading(paragraphs[0], file_number) if paragraphs else None
    if not heading:
        return file_number, fallback, paragraphs
    number, start = heading
    if paragraphs[0][start:start + 1].islower():
        # A sentence that mentions a section, not a heading
        return number, fallback, paragraphs
    title, text = _title_and_text(paragraphs[0], start, pages_text)
    paragraphs = _without_heading(paragraphs, text)
    if file_title and _has_other_sections(paragraphs, number):
        title = file_title
    return number, title or fallback, paragraphs
