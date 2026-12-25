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

"""The slides of a PowerPoint file as HTML, within the document's budget."""
from collections.abc import Callable
import zipfile

from defusedxml import ElementTree as ET

from ....pdf.lists import NestedLists
from ....pdf.ua import is_placeholder_alt
from .chart_numbers import ChartTable, chart_title, chart_tables, value_title
from .office_html import (
    _A,
    _C,
    _CHART_COLUMNS,
    _MAX_ALT_CHARS,
    _MAX_CHARTS,
    _MC,
    _P,
    _R,
    Budget,
    _Package,
    _is_decorative,
    _is_on,
    _span,
    escape_html,
    table_html,
)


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


def _paragraphs(shape, budget: Budget) -> list[tuple]:
    found = [(p, _drawing_text(p, budget)) for p in shape.iter(f"{_A}p")]
    return [(p, text) for p, text in found if text and budget.line()]


def _add_lists(out: list[str], paragraphs: list[tuple]) -> None:
    lists = NestedLists(out)
    for p, text in paragraphs:
        props = p.find(f"{_A}pPr")
        lists.add(int(props.get("lvl") or 0) if props is not None else 0, "ul", text)
    lists.close()


def _picture_shape_html(pkg: _Package, shape, rels: dict[str, tuple[str, bool]]) -> list[str]:
    budget = pkg.budget
    if _is_decorative(shape, budget):
        return []
    info = shape.find(f"{_P}nvPicPr/{_P}cNvPr")
    alt = (info.get("descr") or info.get("title") or "") if info is not None else ""
    out = []
    for blip in shape.iter(f"{_A}blip"):
        if not budget.line():
            break
        out.append(f"<p>{pkg.image(rels.get(blip.get(f'{_R}embed') or '', ('', False))[0], alt)}</p>")
    return out


def _slide_table_rows(table, budget: Budget) -> list[list[dict]]:
    rows: list[list[dict]] = []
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
    return rows


def _frame_html(pkg: _Package, frame, rels: dict[str, tuple[str, bool]]) -> list[str]:
    """A table, or a chart or other graphic."""
    budget = pkg.budget
    table = next(frame.iter(f"{_A}tbl"), None)
    if table is None:
        return _graphic_html(pkg, frame, rels) if budget.line() else []
    rows = _slide_table_rows(table, budget)
    if len(rows) > 1:
        return [table_html(rows, 1)]
    return [f"<p>{cell['html']}</p>" for row in rows for cell in row if cell["html"]]


def _slide_html(pkg: _Package, part: str, number: int, tag: str, root) -> str:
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
            paragraphs = _paragraphs(shape, budget)
            if not title and ph is not None and ph.get("type") in ("title", "ctrTitle"):
                title = " ".join(text for _, text in paragraphs)
                continue
            _add_lists(out, paragraphs)
        elif shape.tag == f"{_P}pic":
            out.extend(_picture_shape_html(pkg, shape, rels))
        elif shape.tag == f"{_P}graphicFrame":
            out.extend(_frame_html(pkg, shape, rels))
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
