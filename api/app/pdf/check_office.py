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

"""The checks of Word, Excel and PowerPoint files.

Like every file that check_worker.py loads, this must not import the application.
"""
from collections.abc import Callable, Iterable
import io
import logging
import os
import posixpath
import re
from typing import Any
import zipfile

from defusedxml.ElementTree import fromstring as safe_fromstring

from ..text.words import counted
from .check_report import check_result, is_placeholder_alt, is_placeholder_title, score_report
from .languages import is_language_tag

logger = logging.getLogger("pdf_check_worker")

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
        return check_result("title", label, "fail", "No descriptive title is set in the file's properties.")
    return check_result("title", label, "pass", f'Title is set ("{title[:80]}").')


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
    if language and is_language_tag(language):
        return check_result("language", label, "pass", f'Language is set ("{language}").')
    problem = f'"{language[:80]}" is not a language code. Screen readers need one such as en-US.' if language else "No language is set for the document."
    return check_result("language", label, "warn" if ext == ".xlsx" else "fail", problem)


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
        return [check_result("alt_text", label, "fail", f"{len(missing)} of {counted(len(described), 'image has', 'images have')} no description.")]
    return [check_result("alt_text", label, "pass", f"Every image has a description. Images: {len(described)}.")] if described else []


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
        return check_result("headings", title, "fail", f"{len(paragraphs)} paragraphs and none uses a heading style.")
    return check_result("headings", title, "pass", f"{counted(headings, 'heading')}.")


def _word_table_checks(body) -> list[dict[str, str]]:
    headless = 0
    for table in body.iter(f"{_W}tbl"):
        rows = table.findall(f"{_W}tr")
        wide = max((len(r.findall(f"{_W}tc")) for r in rows), default=0)
        if len(rows) >= 2 and wide >= 2 and rows[0].find(f"{_W}trPr/{_W}tblHeader") is None:
            headless += 1
    if not headless:
        return []
    return [check_result("table_headers", "Table Header Rows (WCAG 1.3.1)", "fail",
                   f'{counted(headless, "table has", "tables have")} no row marked "Repeat as header row".')]


def _slide_checks(slides: list) -> list[dict[str, str]]:
    checks: list[dict[str, str]] = []
    untitled = 0
    for slide in slides:
        if not any(ph.get("type") in ("title", "ctrTitle") for ph in slide.iter(f"{_P}ph")):
            untitled += 1
    if untitled:
        checks.append(check_result("headings", "Slide Titles (WCAG 1.3.1)", "fail", f"{counted(untitled, 'slide has', 'slides have')} no title."))
    headless = sum(
        1 for slide in slides for tbl in slide.iter(f"{_A}tbl")
        if len(tbl.findall(f"{_A}tr")) >= 2
        and (tbl.find(f"{_A}tblPr") is None or tbl.find(f"{_A}tblPr").get("firstRow") != "1")
    )
    if headless:
        checks.append(check_result("table_headers", "Table Header Rows (WCAG 1.3.1)", "fail", f"{counted(headless, 'table has', 'tables have')} no header row."))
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
        checks.append(check_result("table_headers", "Table Header Rows (WCAG 1.3.1)", "warn",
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
        checks = [check_result("read", "File Read", "fail", "The file could not be read and checked.")]

    fails = any(c["status"] == "fail" for c in checks)
    return {**score_report(filename, 0, not fails, checks), "filename": filename}
