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

"""Turn DOCX and PPTX XML into HTML that keeps headings, lists, tables and image descriptions.

Callers check the archive budget (``check_unpacked_size``) before opening the ZIP and pass a
``Budget``, which bounds the work done on the XML and the size of the HTML that comes out of it.
"""
from __future__ import annotations

import logging
import html
import posixpath
import zipfile
from collections.abc import Callable

from defusedxml import ElementTree as ET

from ....pdf.check_worker import relationship_targets
from ....pdf.lists import MAX_LIST_DEPTH, NestedLists
from ....pdf.ua import is_placeholder_alt
from .chart_numbers import ChartTable, chart_title, chart_tables, value_title

logger = logging.getLogger(__name__)

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
_P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_WP = "{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}"
_MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
_C = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"
_V = "{urn:schemas-microsoft-com:vml}"

_MAX_IMAGES = 100
_MAX_CHARTS = 100
_CHART_COLUMNS = 7  # of numbers in one table; the page is too narrow for more
_MAX_SPAN = 100
_MAX_ALT_CHARS = 1000
_MAX_URL_CHARS = 2000
_MAX_LABEL_CHARS = 50


def escape_html(text: str) -> str:
    return html.escape(text, quote=True)


class Budget:
    """What one document may use. Running out of XML nodes fails; running out of output shortens."""

    def __init__(self, *, nodes: int, chars: int, lines: int, cells: int, image_chars: int, note: str) -> None:
        self.nodes, self.chars, self.lines, self.cells, self.image_chars = nodes, chars, lines, cells, image_chars
        self.note = note
        self.shortened = False

    def visit(self) -> None:
        self.nodes -= 1
        if self.nodes < 0:
            raise ValueError("Document structure is too complex")

    def walk(self, el):
        """``el.iter()``, counted."""
        for node in el.iter():
            self.visit()
            yield node

    def text(self, value: str) -> str:
        """As much of ``value`` as still fits."""
        if len(value) > self.chars:
            value, self.shortened = value[: self.chars], True
        self.chars -= len(value)
        return value

    def line(self) -> bool:
        if self.lines <= 0:
            self.shortened = True
            return False
        self.lines -= 1
        return True

    def cell(self) -> bool:
        if self.cells <= 0:
            self.shortened = True
            return False
        self.cells -= 1
        return True

    def shortened_note(self) -> str:
        return f"<p>{escape_html(self.note)}</p>" if self.shortened else ""


def _span(value: str | None) -> int:
    return max(1, min(int(value or 1), _MAX_SPAN))


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _is_on(value: str | None) -> bool:
    return (value or "").lower() in ("1", "true", "on")


class _Package:
    """One Office ZIP: bounded XML reads, relationships, images and what could not be shown."""

    def __init__(
        self,
        zf: zipfile.ZipFile,
        read_xml: Callable[[zipfile.ZipFile, str], bytes],
        to_png_b64: Callable[[bytes], str],
        budget: Budget,
    ) -> None:
        self.budget = budget
        self.zf = zf
        self._read_xml = read_xml
        self._to_png_b64 = to_png_b64
        self.names = set(zf.namelist())
        self.images_shown = 0
        self.images_omitted = 0
        self.graphics_omitted = 0
        self.graphic_descriptions: list[str] = []
        self.charts_read = 0

    def xml(self, name: str):
        return ET.fromstring(self._read_xml(self.zf, name)) if name in self.names else None

    def rels(self, part: str) -> dict[str, tuple[str, bool]]:
        """Relationship id -> (target, is_external), with internal targets resolved to ZIP names."""
        folder, base = posixpath.split(part)
        root = self.xml(posixpath.join(folder, "_rels", f"{base}.rels"))
        return relationship_targets(root, part)

    def image(self, target: str, alt: str) -> str:
        alt = alt[:_MAX_ALT_CHARS]
        if target in self.names and self.images_shown < _MAX_IMAGES and self.budget.image_chars > 0:
            try:
                b64 = self._to_png_b64(self.zf.read(target))
            except Exception:  # EMF/WMF and other formats Pillow cannot draw
                logger.debug("Skipped a picture that cannot be drawn", exc_info=True)
            else:
                self.budget.image_chars -= len(b64)
                self.images_shown += 1
                alt = "Image; the original file gives no description" if is_placeholder_alt(alt) else alt
                return (
                    f'<img src="data:image/png;base64,{b64}" alt="{escape_html(alt)}" '
                    'style="max-width:100%;max-height:6in;" />'
                )
        self.images_omitted += 1
        note = "" if is_placeholder_alt(alt) else f": {escape_html(alt)}"
        return f"<em>[Image not shown{note}]</em>"

    def notice(self) -> str:
        missing = []
        if self.images_omitted:
            missing.append(f"{self.images_omitted} image(s)")
        if self.graphics_omitted:
            missing.append(f"{self.graphics_omitted} chart(s) or diagram(s)")
        if not missing:
            return ""
        described = "".join(f"<p>Not shown: {escape_html(text)}</p>" for text in self.graphic_descriptions)
        return f"<p><strong>Not shown here: {' and '.join(missing)}. Ask the City Clerk for the original file.</strong></p>{described}"


def _is_decorative(el, budget: Budget) -> bool:
    return any(_local(sub.tag) == "decorative" and sub.get("val") in ("1", "true") for sub in budget.walk(el))


def table_html(rows: list[list[dict]], header_rows: int, *, caption: str = "") -> str:
    """Cells are {"html", "colspan", "rowspan", "row_header"}; the first ``header_rows`` rows become column headers."""
    def _cell(cell: dict, tag: str) -> str:
        attrs = ' scope="col"' if tag == "th" else ""
        if tag == "td" and cell.get("row_header"):
            tag, attrs = "th", ' scope="row"'
        for key in ("colspan", "rowspan"):
            if cell.get(key, 1) > 1:
                attrs += f' {key}="{cell[key]}"'
        return f"<{tag}{attrs}>{cell['html']}</{tag}>"

    head = "".join("<tr>" + "".join(_cell(c, "th") for c in r) + "</tr>" for r in rows[:header_rows])
    body = "".join("<tr>" + "".join(_cell(c, "td") for c in r) + "</tr>" for r in rows[header_rows:])
    return (
        '<table class="att-table">' + (f"<caption>{caption}</caption>" if caption else "") +
        f"<thead>{head}</thead>" + (f"<tbody>{body}</tbody>" if body else "") + "</table>"
    )


def _roman(number: int) -> str:
    out = ""
    for value, symbol in (
        (1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"), (90, "xc"),
        (50, "l"), (40, "xl"), (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i"),
    ):
        while number >= value:
            out += symbol
            number -= value
    return out


def _format_number(number: int, fmt: str) -> str:
    if fmt in ("lowerLetter", "upperLetter") and 0 < number <= 780:
        letter = chr(ord("a") + (number - 1) % 26) * ((number - 1) // 26 + 1)
        return letter.upper() if fmt == "upperLetter" else letter
    if fmt in ("lowerRoman", "upperRoman") and 0 < number < 4000:
        roman = _roman(number)
        return roman.upper() if fmt == "upperRoman" else roman
    return str(number)


def _table_rows(el, budget: Budget):
    """This table's rows, including those inside content controls, but not rows of nested tables."""
    for child in el:
        budget.visit()
        if child.tag == f"{_W}tr":
            yield child
        elif child.tag != f"{_W}tbl":
            yield from _table_rows(child, budget)


# ---------------------------------------------------------------- DOCX
class _Docx:
    def __init__(self, pkg: _Package, top_level: int) -> None:
        self.pkg = pkg
        self.budget = pkg.budget
        self.top_level = top_level
        self.rels = pkg.rels("word/document.xml")
        self.styles = self._read_styles()
        self.nums = self._read_numbering()
        self.counters: dict[str, dict[int, int]] = {}
        self.heading_stack: list[int] = []
        self.notes: list[tuple[str, str]] = []
        self.paragraph_hidden = False

    def _read_styles(self) -> dict[str, dict]:
        root = self.pkg.xml("word/styles.xml")
        styles: dict[str, dict] = {}
        for st in (root.iter(f"{_W}style") if root is not None else []):
            name = st.find(f"{_W}name")
            based = st.find(f"{_W}basedOn")
            styles[st.get(f"{_W}styleId") or ""] = {
                "name": (name.get(f"{_W}val") if name is not None else "") or "",
                "based": based.get(f"{_W}val") if based is not None else None,
                "ppr": st.find(f"{_W}pPr"),
                "rpr": st.find(f"{_W}rPr"),
            }
        return styles

    def _style_chain(self, style_id: str | None):
        seen: set[str] = set()
        while style_id and style_id not in seen:
            seen.add(style_id)
            self.budget.visit()
            style = self.styles.get(style_id) or {"name": style_id, "based": None, "ppr": None, "rpr": None}
            yield style
            style_id = style["based"]

    def _hides_text(self, props, style_id: str | None) -> bool | None:
        """Whether run properties, or else a style, mark text as hidden. None when neither says."""
        for rpr in [props] + [s["rpr"] for s in self._style_chain(style_id)]:
            vanish = rpr.find(f"{_W}vanish") if rpr is not None else None
            if vanish is not None:
                return _is_on(vanish.get(f"{_W}val", "1"))
        return None

    def _is_hidden_run(self, run) -> bool:
        rpr = run.find(f"{_W}rPr")
        style = rpr.find(f"{_W}rStyle") if rpr is not None else None
        hidden = self._hides_text(rpr, style.get(f"{_W}val") if style is not None else None)
        return self.paragraph_hidden if hidden is None else hidden

    def _enter_paragraph(self, p) -> str | None:
        """Remember whether this paragraph's style hides its text. Returns the style."""
        style = p.find(f"{_W}pPr/{_W}pStyle")
        style_id = style.get(f"{_W}val") if style is not None else None
        self.paragraph_hidden = bool(self._hides_text(None, style_id))
        return style_id

    def _read_numbering(self) -> dict[str, tuple[str, dict[int, tuple[str, str, int]]]]:
        root = self.pkg.xml("word/numbering.xml")
        if root is None:
            return {}

        def _val(el, tag: str, default: str) -> str:
            child = el.find(f"{_W}{tag}")
            return child.get(f"{_W}val", default) if child is not None else default

        abstract = {
            a.get(f"{_W}abstractNumId"): {
                int(lvl.get(f"{_W}ilvl") or 0): (
                    _val(lvl, "numFmt", "decimal"), _val(lvl, "lvlText", "")[:_MAX_LABEL_CHARS],
                    int(_val(lvl, "start", "1")),
                )
                for lvl in a.findall(f"{_W}lvl")
            }
            for a in root.findall(f"{_W}abstractNum")
        }
        nums = {}
        for num in root.findall(f"{_W}num"):
            ref = _val(num, "abstractNumId", "")
            nums[num.get(f"{_W}numId") or ""] = (ref, abstract.get(ref, {}))
        return nums

    def _heading_level(self, ppr, style_id: str | None) -> int:
        for props in [ppr] + [s["ppr"] for s in self._style_chain(style_id)]:
            outline = props.find(f"{_W}outlineLvl") if props is not None else None
            if outline is not None:
                value = int(outline.get(f"{_W}val") or 9)
                return value + 1 if value < 9 else 0
        for style in self._style_chain(style_id):
            name = style["name"].lower().replace(" ", "")
            if name == "title":
                return 1
            if name.startswith("heading") and name[7:].isdigit():
                return int(name[7:])
        return 0

    def _list_info(self, ppr, style_id: str | None) -> tuple[int, str, str] | None:
        """(depth, "ul"|"ol", number label) for a list paragraph."""
        num_id, ilvl = None, 0
        for props in [ppr] + [s["ppr"] for s in self._style_chain(style_id)]:
            num_pr = props.find(f"{_W}numPr") if props is not None else None
            if num_pr is None:
                continue
            level_el, num_el = num_pr.find(f"{_W}ilvl"), num_pr.find(f"{_W}numId")
            if level_el is not None:
                ilvl = max(0, min(int(level_el.get(f"{_W}val") or 0), MAX_LIST_DEPTH))
            if num_el is not None:
                num_id = num_el.get(f"{_W}val")
                break
        if num_id is None and any(s["name"].lower().startswith("list bullet") for s in self._style_chain(style_id)):
            return ilvl, "ul", ""
        if num_id in (None, "0"):
            return None
        abstract_id, levels = self.nums.get(num_id, ("", {}))
        fmt, text, start = levels.get(ilvl, ("bullet", "", 1))
        if fmt in ("bullet", "none"):
            return ilvl, "ul", ""
        counts = self.counters.setdefault(abstract_id, {})
        counts[ilvl] = counts.get(ilvl, start - 1) + 1
        for deeper in [k for k in counts if k > ilvl]:
            del counts[deeper]
        label = text or f"%{ilvl + 1}."
        for level in range(ilvl + 1):
            level_fmt, _, level_start = levels.get(level, ("decimal", "", 1))
            label = label.replace(f"%{level + 1}", _format_number(counts.get(level, level_start), level_fmt))
        return ilvl, "ol", label

    def _inline(self, el, extra: list) -> str:
        """Text, links, breaks and pictures of one paragraph; text boxes are queued in ``extra``."""
        self.budget.visit()
        tag = el.tag
        if tag == f"{_W}t":
            return escape_html(self.budget.text(el.text or ""))
        if tag == f"{_W}tab":
            return " "
        if tag in (f"{_W}br", f"{_W}cr"):
            return "" if el.get(f"{_W}type") == "page" or not self.budget.line() else "<br/>"
        if tag in (f"{_W}del", f"{_W}moveFrom", f"{_W}pPr", f"{_W}rPr", f"{_W}instrText", f"{_MC}Fallback") or (
            tag == f"{_W}r" and self._is_hidden_run(el)
        ):
            return ""
        if tag in (f"{_W}footnoteReference", f"{_W}endnoteReference"):
            kind = "footnotes" if tag == f"{_W}footnoteReference" else "endnotes"
            if not self.budget.line():
                return ""
            self.notes.append((kind, el.get(f"{_W}id") or ""))
            return f"<sup>[{len(self.notes)}]</sup>"
        if tag in (f"{_W}drawing", f"{_W}pict", f"{_W}object"):
            return self._drawing(el, extra)
        inner = "".join(self._inline(child, extra) for child in el)
        if tag == f"{_W}hyperlink" and inner.strip():
            target, external = self.rels.get(el.get(f"{_R}id") or "", ("", False))
            if (
                external and target.lower().startswith(("http://", "https://", "mailto:"))
                and len(target) <= _MAX_URL_CHARS and self.budget.text(target) == target
            ):
                return f'<a href="{escape_html(target)}">{inner}</a>'
        return inner

    def _drawing(self, el, extra: list) -> str:
        nodes = list(self.budget.walk(el))
        if any(n.tag == f"{_WP}docPr" and _is_on(n.get("hidden")) for n in nodes):
            return ""
        extra.extend(n for n in nodes if n.tag == f"{_W}txbxContent")
        if _is_decorative(el, self.budget):
            return ""
        alt = ""
        for sub in nodes:
            if sub.tag == f"{_WP}docPr":
                alt = sub.get("descr") or sub.get("title") or ""
            elif sub.tag == f"{_V}shape":
                alt = sub.get("alt") or alt
        ids = [n.get(f"{_R}embed") for n in nodes if n.tag == f"{_A}blip"]
        ids += [n.get(f"{_R}id") for n in nodes if n.tag == f"{_V}imagedata"]
        out = "".join(
            self.pkg.image(self.rels.get(rid or "", ("", False))[0], alt) for rid in ids if self.budget.line()
        )
        if not ids and any(_local(sub.tag) in ("chart", "relIds", "OLEObject") for sub in nodes):
            self.pkg.graphics_omitted += 1
            if not is_placeholder_alt(alt):
                self.pkg.graphic_descriptions.append(self.budget.text(alt[:_MAX_ALT_CHARS]))
        return out

    def blocks(self, container) -> list[str]:
        out: list[str] = []
        lists = NestedLists(out)
        self._walk(container, out, lists)
        lists.close()
        return out

    def _walk(self, container, out: list[str], lists: NestedLists) -> None:
        for el in container:
            self.budget.visit()
            if self.budget.shortened:
                break
            if el.tag == f"{_W}p":
                self._paragraph(el, out, lists)
            elif el.tag == f"{_W}tbl":
                lists.close()
                out.append(self._table(el))
            elif el.tag not in (f"{_W}del", f"{_MC}Fallback", f"{_W}sectPr", f"{_W}tcPr", f"{_W}sdtPr"):
                self._walk(el, out, lists)  # content controls, tracked insertions

    def _paragraph(self, p, out: list[str], lists: NestedLists) -> None:
        ppr = p.find(f"{_W}pPr")
        style_id = self._enter_paragraph(p)
        extra: list = []
        content = "".join(self._inline(child, extra) for child in p).strip()
        if content and self.budget.line():
            level = self._heading_level(ppr, style_id)
            info = self._list_info(ppr, style_id)
            if level:
                lists.close()
                # Renumber relative to the attachment title so that no heading level is skipped.
                while self.heading_stack and self.heading_stack[-1] >= level:
                    self.heading_stack.pop()
                self.heading_stack.append(level)
                tag = f"h{min(6, self.top_level + len(self.heading_stack) - 1)}"
                label = f"{escape_html(self.budget.text(info[2]))} " if info and info[2] else ""
                out.append(f"<{tag}>{label}{content}</{tag}>")
            elif info:
                depth, kind, label = info
                lists.add(depth, kind, f"{escape_html(self.budget.text(label))} {content}" if label else content)
            else:
                lists.close()
                out.append(f"<p>{content}</p>")
        for box in extra:
            lists.close()
            self._walk(box, out, lists)

    def _table(self, tbl) -> str:
        rows: list[list[dict]] = []
        flagged = 0
        merging: dict[int, dict] = {}
        for tr in _table_rows(tbl, self.budget):
            if not self.budget.cell():  # a row costs as much as a cell, so empty rows are bounded too
                break
            hidden = tr.find(f"{_W}trPr/{_W}hidden")
            if hidden is not None and _is_on(hidden.get(f"{_W}val", "1")):
                continue
            row: list[dict] = []
            column = 0
            for tc in tr.findall(f"{_W}tc"):
                if not self.budget.cell():
                    break
                span_el = tc.find(f"{_W}tcPr/{_W}gridSpan")
                span = _span(span_el.get(f"{_W}val") if span_el is not None else None)
                merge = tc.find(f"{_W}tcPr/{_W}vMerge")
                if merge is not None and merge.get(f"{_W}val") != "restart" and column in merging:
                    merging[column]["rowspan"] = min(merging[column]["rowspan"] + 1, _MAX_SPAN)
                else:
                    blocks = self.blocks(tc)
                    cell = {"blocks": blocks, "colspan": span, "rowspan": 1}
                    cell["html"] = "".join(blocks)
                    row.append(cell)
                    merging.pop(column, None)
                    if merge is not None:
                        merging[column] = cell
                column += span
            if tr.find(f"{_W}trPr/{_W}tblHeader") is not None and flagged == len(rows):
                flagged += 1
            rows.append(row)
        if len(rows) < 2:  # a single row lays out text; it is not a data table
            return "".join(cell["html"] for row in rows for cell in row)
        return table_html(rows, flagged if 0 < flagged < len(rows) else 1)

    def _note_text(self, el) -> str:
        self.budget.visit()
        if el.tag == f"{_W}t":
            return el.text or ""
        if el.tag == f"{_W}p":
            self._enter_paragraph(el)
        if el.tag == f"{_W}r" and self._is_hidden_run(el):
            return ""
        return "".join(self._note_text(child) for child in el)

    def note_blocks(self) -> list[str]:
        if not self.notes:
            return []
        found: dict[tuple[str, str], str] = {}
        for kind in ("footnotes", "endnotes"):
            root = self.pkg.xml(f"word/{kind}.xml")
            for note in (root if root is not None else []):
                found[(kind, note.get(f"{_W}id") or "")] = self._note_text(note).strip()
        return [
            f"<p>[{n}] {escape_html(self.budget.text(found.get(key, '')))}</p>" for n, key in enumerate(self.notes, start=1)
        ]


def docx_html(
    zf: zipfile.ZipFile,
    read_xml: Callable[[zipfile.ZipFile, str], bytes],
    to_png_b64: Callable[[bytes], str],
    *,
    top_level: int,
    budget: Budget,
) -> str:
    pkg = _Package(zf, read_xml, to_png_b64, budget)
    root = ET.fromstring(read_xml(zf, "word/document.xml"))
    body = root.find(f"{_W}body")
    converter = _Docx(pkg, top_level)
    blocks = converter.blocks(body if body is not None else root)
    blocks += converter.note_blocks()
    if not blocks:
        blocks = ["<p>(Empty document)</p>"]
    return pkg.notice() + "\n".join(blocks) + budget.shortened_note()


# ---------------------------------------------------------------- PPTX
def _drawing_text(paragraph, budget: Budget) -> str:
    """Text of one paragraph. Nested paragraphs are read again inside their parent, so the work is counted."""
    parts = []
    for el in budget.walk(paragraph):
        if el.tag == f"{_A}t":
            parts.append(escape_html(budget.text(el.text or "")))
        elif el.tag == f"{_A}br" and budget.line():
            parts.append("<br/>")
    return "".join(parts).strip()


def _slide_shapes(tree, budget: Budget):
    for el in tree:
        budget.visit()
        info = el.find(f"*/{_P}cNvPr")
        if info is not None and _is_on(info.get("hidden")) and el.tag not in (f"{_MC}AlternateContent", f"{_MC}Choice"):
            continue
        if el.tag in (f"{_P}grpSp", f"{_MC}AlternateContent", f"{_MC}Choice"):
            yield from _slide_shapes(el, budget)
        else:
            yield el


def _chart_table_html(table: ChartTable, caption: str, budget: Budget) -> list[str]:
    """The numbers of a chart, in as many tables as its columns need."""
    def cell(text: str, **extra) -> dict:
        return {"html": escape_html(budget.text(text[:_MAX_ALT_CHARS])), **extra}

    out = []
    for start in range(0, len(table.columns), _CHART_COLUMNS):
        columns = table.columns[start:start + _CHART_COLUMNS]
        rows = [[cell(table.corner), *(cell(name) for name, _ in columns)]]
        for index, label in table.labels.items():
            if not all(budget.cell() for _ in range(len(columns) + 1)):
                break
            rows.append([cell(label, row_header=True), *(cell(values.get(index, "")) for _, values in columns)])
        out.append(table_html(rows, 1, caption=caption))
    return out


def _graphic_html(pkg: _Package, frame, rels: dict[str, tuple[str, bool]]) -> list[str]:
    """A chart as a table of the numbers stored with it. Other graphics, and charts without numbers, get a note."""
    budget = pkg.budget
    if _is_decorative(frame, budget):
        return []
    data = frame.find(f"{_A}graphic/{_A}graphicData")
    uri = (data.get("uri") or "") if data is not None else ""
    kind = "Chart" if "chart" in uri else "Diagram" if uri.endswith("/diagram") else "Graphic"
    info = frame.find(f"{_P}nvGraphicFramePr/{_P}cNvPr")
    alt = ((info.get("descr") or info.get("title") or "") if info is not None else "")[:_MAX_ALT_CHARS]
    described = "" if is_placeholder_alt(alt) else escape_html(budget.text(alt))

    chart = data.find(f"{_C}chart") if data is not None else None
    if chart is not None and pkg.charts_read < _MAX_CHARTS:
        pkg.charts_read += 1
        try:
            root = pkg.xml(rels.get(chart.get(f"{_R}id") or "", ("", False))[0])
        except ET.ParseError:
            root = None
        if root is not None:
            for _ in budget.walk(root):  # counts the work of reading it
                pass
            try:
                numbers = chart_tables(root)
            except ValueError:  # a point with a number that is not one
                numbers = []
            title = escape_html(budget.text(chart_title(root)[:_MAX_ALT_CHARS]))
            caption = "Chart shown as a table" + (f": {title}" if title else "")
            if values := value_title(root)[:_MAX_ALT_CHARS]:
                caption += f". Values: {escape_html(budget.text(values))}"
            tables = [html for table in numbers for html in _chart_table_html(table, caption, budget)]
            if tables:
                return [f"<p>{described}</p>", *tables] if described else tables
    return [
        f"<p><strong>[{kind} not shown here{f': {described}' if described else ''}. "
        "Ask the City Clerk for the original file.]</strong></p>"
    ]


def _slide_html(pkg: _Package, part: str, number: int, tag: str, root) -> str:  # noqa: C901, PLR0912
    budget = pkg.budget
    rels = pkg.rels(part)
    tree = root.find(f"{_P}cSld/{_P}spTree")
    title, out = "", []
    if tree is None:  # no shape tree: keep whatever text the slide has
        out = [
            f"<p>{text}</p>"
            for text in (_drawing_text(p, budget) for p in root.iter(f"{_A}p"))
            if text and budget.line()
        ]
    for shape in _slide_shapes(tree if tree is not None else [], budget):
        if shape.tag == f"{_P}sp":
            ph = shape.find(f"{_P}nvSpPr/{_P}nvPr/{_P}ph")
            paragraphs = [(p, _drawing_text(p, budget)) for p in shape.iter(f"{_A}p")]
            paragraphs = [(p, text) for p, text in paragraphs if text and budget.line()]
            if not title and ph is not None and ph.get("type") in ("title", "ctrTitle"):
                title = " ".join(text for _, text in paragraphs)
                continue
            lists = NestedLists(out)
            for p, text in paragraphs:
                props = p.find(f"{_A}pPr")
                lists.add(int(props.get("lvl") or 0) if props is not None else 0, "ul", text)
            lists.close()
        elif shape.tag == f"{_P}pic":
            if _is_decorative(shape, budget):
                continue
            info = shape.find(f"{_P}nvPicPr/{_P}cNvPr")
            alt = (info.get("descr") or info.get("title") or "") if info is not None else ""
            for blip in shape.iter(f"{_A}blip"):
                if not budget.line():
                    break
                out.append(f"<p>{pkg.image(rels.get(blip.get(f'{_R}embed') or '', ('', False))[0], alt)}</p>")
        elif shape.tag == f"{_P}graphicFrame":
            table = next(shape.iter(f"{_A}tbl"), None)
            if table is None:
                if budget.line():
                    out.extend(_graphic_html(pkg, shape, rels))
                continue
            rows = []
            for tr in table.findall(f"{_A}tr"):
                if not budget.cell():
                    break
                row = []
                for tc in tr.findall(f"{_A}tc"):
                    if tc.get("hMerge") in ("1", "true") or tc.get("vMerge") in ("1", "true"):
                        continue
                    if not budget.cell():
                        break
                    texts = (_drawing_text(p, budget) for p in tc.iter(f"{_A}p"))
                    row.append({
                        "html": "<br/>".join(t for t in texts if t and budget.line()),
                        "colspan": _span(tc.get("gridSpan")),
                        "rowspan": _span(tc.get("rowSpan")),
                    })
                rows.append(row)
            if len(rows) > 1:
                out.append(table_html(rows, 1))
            else:
                out.extend(f"<p>{cell['html']}</p>" for row in rows for cell in row if cell["html"])
    heading = f"Slide {number}: {title}" if title else f"Slide {number}"
    return f"<{tag}>{heading}</{tag}>" + ("".join(out) or ("" if title else "<p>(No text on slide)</p>"))


def pptx_slide_html(
    zf: zipfile.ZipFile,
    read_xml: Callable[[zipfile.ZipFile, str], bytes],
    to_png_b64: Callable[[bytes], str],
    slides: list[str],
    *,
    heading_tag: str,
    budget: Budget,
) -> list[str]:
    pkg = _Package(zf, read_xml, to_png_b64, budget)
    parts = []
    for number, name in enumerate(slides, start=1):
        if budget.shortened:
            break
        root = ET.fromstring(read_xml(zf, name))
        if _is_on(root.get("show", "1")):  # a slide hidden from the show keeps its number and is left out
            parts.append(_slide_html(pkg, name, number, heading_tag, root))
    return [pkg.notice(), *parts, budget.shortened_note()]
