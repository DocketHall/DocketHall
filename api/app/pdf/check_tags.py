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

"""The tag tree of a PDF and the marks on its page content.

Like every file that check_worker.py loads, this must not import the application.
"""
from collections.abc import Iterator
import logging
import re
from typing import Any

import pymupdf as fitz
from pypdf import PdfReader

logger = logging.getLogger("pdf_check_worker")

_MAX_CONTENT_SCAN_BYTES = 40 * 1024 * 1024
_HEADING_ROLES = frozenset({"H", "H1", "H2", "H3", "H4", "H5", "H6", "Title"})
_PAGE_NUMBER_RE = re.compile(r"(?:page\s+)?\d{1,4}(?:\s*(?:of|/)\s*\d{1,4})?", re.IGNORECASE)


def resolve_object(obj: Any) -> Any:
    try:
        return obj.get_object()
    except Exception:
        logger.debug("Could not resolve a PDF object", exc_info=True)
        return obj


def _page_numbers(reader: PdfReader) -> dict:
    """Page number (from 1) by the object number of the page."""
    try:
        return {ref.idnum: n for n, page in enumerate(reader.pages, 1) if (ref := page.indirect_reference) is not None}
    except Exception:
        logger.debug("Could not number the pages", exc_info=True)
        return {}


# A node still to visit: (node, table it sits in, row it sits in, page number)
_Pending = tuple[Any, dict | None, dict | None, int]


class _TagTreeWalk:
    """One pass over a tag tree, collecting what ``analyze_structure`` reports."""

    def __init__(self, reader: PdfReader, role_map: Any, out: dict[str, Any]) -> None:
        self.role_map = role_map
        self.page_numbers = _page_numbers(reader)
        self.out = out
        self.marks: dict[Any, set[int]] = out["marks"]
        self.seen: set[int] = set()
        self.stack: list[_Pending] = []

    def run(self, top: Any) -> None:
        self.stack.append((top, None, None, 0))
        while self.stack and len(self.seen) < 500_000:
            self._visit(*self.stack.pop())
        if self.stack:
            self.out["marks"] = None

    def _visit(self, ref: Any, table: dict | None, row: dict | None, page: int) -> None:
        idnum = getattr(ref, "idnum", None)
        node = resolve_object(ref)
        if isinstance(node, list):
            self.stack.extend((child, table, row, page) for child in reversed(node))
        elif isinstance(node, int):
            self.out["content_refs"] += 1
            self.marks.setdefault(page, set()).add(int(node))
        elif isinstance(node, dict):
            marker = idnum if idnum is not None else id(node)
            if marker not in self.seen:
                self.seen.add(marker)
                self._element(node, table, row, page)

    def _element(self, node: Any, table: dict | None, row: dict | None, page: int) -> None:
        pg = node.raw_get("/Pg") if "/Pg" in node and hasattr(node, "raw_get") else None
        page = self.page_numbers.get(getattr(pg, "idnum", None), page)
        if node.get("/Type") in ("/MCR", "/OBJR"):
            self._content_reference(node, page)
            return
        table, row = self._record_role(node, table, row, page)
        if "/K" in node:
            self.stack.append((node.raw_get("/K") if hasattr(node, "raw_get") else node.get("/K"), table, row, page))

    def _content_reference(self, node: Any, page: int) -> None:
        self.out["content_refs"] += 1
        if isinstance(number := node.get("/MCID"), int):
            form = getattr(node.raw_get("/Stm"), "idnum", None) if "/Stm" in node and hasattr(node, "raw_get") else None
            self.marks.setdefault(page if form is None else ("form", form), set()).add(int(number))

    def _standard_role(self, name: str) -> str:
        for _ in range(5):
            if name not in self.role_map:
                break
            name = str(self.role_map[name])
        return name.lstrip("/")

    def _record_role(
        self, node: Any, table: dict | None, row: dict | None, page: int
    ) -> tuple[dict | None, dict | None]:
        """Count a heading, figure or table part. Gives the table and row that the node's children sit in."""
        role = self._standard_role(str(node.get("/S") or ""))
        if role in _HEADING_ROLES:
            self.out["headings"] += 1
        elif role == "Figure":
            alt = node.get("/Alt")
            if alt is None:
                alt = node.get("/ActualText")
            self.out["figures"].append({"alt": None if alt is None else str(resolve_object(alt)), "page": page})
        elif role == "Table":
            table = {"rows": [], "headers": 0, "page": page}
            row = None
            self.out["tables"].append(table)
        elif role == "TR" and table is not None:
            row = {"cells": 0}
            table["rows"].append(row)
        elif role in ("TH", "TD") and row is not None:
            row["cells"] += 1
            if role == "TH" and table is not None:
                table["headers"] += 1
        return table, row


def analyze_structure(reader: PdfReader) -> dict[str, Any]:
    """Walk the tag tree: tagged content count, headings, figures and tables.

    ``marks`` holds the numbers of the marked content the tree refers to, by page number (0 when the tree names no
    page) or by the object number of the form they are in. It is None when the tree is too large to read whole.
    """
    out: dict[str, Any] = {"content_refs": 0, "headings": 0, "figures": [], "tables": [], "marks": {}}
    root = resolve_object(reader.trailer.get("/Root")) or {}
    tree = resolve_object(root.get("/StructTreeRoot"))
    if isinstance(tree, dict):
        _TagTreeWalk(reader, resolve_object(tree.get("/RoleMap")) or {}, out).run(tree.get("/K"))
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
        named = resolve_object(properties.get(operands[-1].decode("latin-1")))
        if isinstance(named, dict) and isinstance(named.get("/MCID"), int):
            return int(named["/MCID"])
    return None


def _opening_mark(
    token: bytes, operands: list[bytes], properties: Any, marks: set[int] | None
) -> str:
    """What the mark that a BMC or BDC opens says about its content."""
    tag = next((t for t in operands if t[:1] == b"/"), b"")
    number = _mark_number(operands, properties) if token == b"BDC" else None
    if tag == b"/Artifact":
        return DECORATION
    if number is not None:
        return TAGGED if marks is None or number in marks else NOT_IN_TREE
    return ""


def _drawn(token: bytes, operands: list[bytes], xobjects: Any) -> tuple[bool, Any]:
    """Whether an instruction draws text, a picture or a form, and the picture or form object if it is one."""
    if token in (b"Tj", b"TJ", b"'", b'"'):
        return any(t[:1] in (b"(", b"<") and t.strip(b"()<> \r\n") for t in operands), None
    if token.startswith(b"BI") and token.endswith(b"EI"):
        return True, None
    if token == b"Do" and operands:
        name = operands[-1].decode("latin-1")
        if name in xobjects:
            return True, xobjects.raw_get(name) if hasattr(xobjects, "raw_get") else xobjects[name]
    return False, None


def drawings(data: bytes, resources: Any, marks: set[int] | None) -> Iterator[tuple[int, int, str, Any]]:
    """Each piece of text, picture or form a content stream draws.

    Gives where its instruction starts and ends, what its marks say, and the picture or form object if it is one.
    ``marks`` are the numbers the tag tree refers to on this stream, or None to accept them all.
    """
    resources = resolve_object(resources) or {}
    xobjects = resolve_object(resources.get("/XObject")) or {}
    properties = resolve_object(resources.get("/Properties")) or {}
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
        if token in (b"BMC", b"BDC"):
            around.append(_opening_mark(token, operands, properties, marks))
        elif token == b"EMC":
            if around:
                around.pop()
        else:
            draws, ref = _drawn(token, operands, xobjects)
            if draws:
                state = next((s for s in (DECORATION, TAGGED, NOT_IN_TREE) if s in around), LOOSE)
                yield start, match.end(), state, ref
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
        obj = resolve_object(ref)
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
