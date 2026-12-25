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

"""The numbers that PowerPoint stores with a chart, as rows and columns.

A chart part keeps a copy of the cells it was drawn from: a label for each point, and each series' values.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from openpyxl.styles.numbers import is_date_format
from openpyxl.utils.datetime import CALENDAR_MAC_1904, CALENDAR_WINDOWS_1900, from_excel

_A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
_C = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"


# Excel allows no longer number format.
_MAX_FORMAT_CHARS = 255
# More than a packet shows of one document.
_MAX_POINTS = 10_000
_MAX_LABEL_LEVELS = 10
# A label of an outer level is repeated at every point below it.
_MAX_JOINED_LABEL_CHARS = 200


@dataclass
class ChartTable:
    """``labels`` and each column's values are keyed by the number of the point."""

    corner: str
    labels: dict[int, str]
    columns: list[tuple[str, dict[int, str]]]


def _date_text(value: float, code: str, epoch) -> str:
    moment = from_excel(value, epoch)
    code = re.sub(r'"[^"]*"|\[[^\]]*\]', "", code).lower()
    if "h" in code or "s" in code or not hasattr(moment, "year"):
        return str(moment)
    if "d" in code:
        return f"{moment:%B} {moment.day}, {moment.year}"
    if "m" in code:
        return f"{moment:%B %Y}" if "y" in code else f"{moment:%B}"
    return str(moment.year)


def number_text(raw: str, code: str, epoch=CALENDAR_WINDOWS_1900) -> str:
    """A stored number as the chart's number format shows it: dates, percent, currency sign, decimals."""
    if len(code) > _MAX_FORMAT_CHARS:
        code = "General"
    try:
        value = float(raw)
        if is_date_format(code):
            return _date_text(value, code, epoch)
    except (ValueError, OverflowError, TypeError):
        return raw  # such as #N/A
    shown = re.sub(r"\[\$([^\[\]-]*)(?:-[^\[\]]*)?\]", r"\1", code.split(";")[0])
    sign = next((c for c in shown if c in "$€£¥"), "")
    shown = re.sub(r'"[^"]*"|\\.|\[[^\]]*\]', "", shown)
    percent = "%" if "%" in shown else ""
    value = value * 100 if percent else value
    comma = "," if "#,#" in shown or "0,0" in shown else ""
    if "0" in shown and "E" not in shown.upper():  # "General" and fractions have no 0
        decimals = re.search(r"\.([0#?]+)", shown)
        text = f"{abs(value):{comma}.{min(len(decimals[1]), 15) if decimals else 0}f}"
    else:
        text = f"{abs(value):.15g}"
    return f"{'-' if value < 0 and text.strip('0.,') else ''}{sign}{text}{percent}"


def _points(holder, epoch) -> dict[int, str]:
    """Point number -> text, from the copy of the cells that ``holder`` refers to."""
    if holder is None:
        return {}
    levels = []
    for cache in holder.iter():
        if cache.tag not in (f"{_C}strCache", f"{_C}numCache", f"{_C}strLit", f"{_C}numLit", f"{_C}lvl"):
            continue
        code = cache.findtext(f"{_C}formatCode") or "General"
        numeric = cache.tag in (f"{_C}numCache", f"{_C}numLit")
        points = {}
        for point in cache.findall(f"{_C}pt")[:_MAX_POINTS]:
            text = (point.findtext(f"{_C}v") or "").strip()
            points[int(point.get("idx") or 0)] = number_text(text, point.get("formatCode") or code, epoch) if numeric else text
        levels.append(points)
    if not levels:
        return {}
    # Labels in several levels: the first is the closest to the axis, and an outer one holds until the next
    labels = dict(sorted(levels[0].items()))
    for outer in levels[1:_MAX_LABEL_LEVELS]:
        starts, current = sorted(outer.items(), reverse=True), ""
        for index in labels:
            while starts and starts[-1][0] <= index:
                current = starts.pop()[1]
            labels[index] = (f"{current}, {labels[index]}" if current else labels[index])[:_MAX_JOINED_LABEL_CHARS]
    return labels


def _title_text(holder) -> str:
    title = holder.find(f"{_C}title") if holder is not None else None
    if title is None:
        return ""
    texts = [t.text or "" for t in title.iter(f"{_A}t")] or [v.text or "" for v in title.iter(f"{_C}v")]
    return " ".join("".join(texts).split())


def chart_title(root) -> str:
    return _title_text(root.find(f"{_C}chart"))


def value_title(root) -> str:
    """What the numbers are, from the titles of the value axes: often the only place that gives the unit."""
    plot = root.find(f"{_C}chart/{_C}plotArea")
    axes = [] if plot is None else plot.findall(f"{_C}valAx")
    return ", ".join(dict.fromkeys(t for t in map(_title_text, axes) if t))


def _series_columns(series, number: int, epoch) -> list[tuple[str, dict[int, str]]]:
    tx = series.find(f"{_C}tx")
    name = " ".join(_points(tx, epoch).values()) or ((tx.findtext(f"{_C}v") or "") if tx is not None else "")
    name = name.strip() or f"Series {number}"
    values = series.find(f"{_C}val")
    columns = [(name, _points(values if values is not None else series.find(f"{_C}yVal"), epoch))]
    sizes = _points(series.find(f"{_C}bubbleSize"), epoch)
    return columns + ([(f"{name} (size)", sizes)] if sizes else [])


def chart_tables(root) -> list[ChartTable]:
    """One table for all the series that share their labels, which is nearly always every series."""
    date1904 = root.find(f"{_C}date1904")
    epoch = CALENDAR_MAC_1904 if date1904 is not None and date1904.get("val", "1") in ("1", "true") else CALENDAR_WINDOWS_1900
    plot = root.find(f"{_C}chart/{_C}plotArea")
    if plot is None:
        return []
    axis = plot.find(f"{_C}catAx")
    corner = _title_text(axis if axis is not None else plot.find(f"{_C}dateAx"))
    tables: list[ChartTable] = []
    for number, series in enumerate(plot.iter(f"{_C}ser"), start=1):
        columns = _series_columns(series, number, epoch)
        if not any(values for _, values in columns):
            continue
        labels_from = series.find(f"{_C}cat")
        scattered = labels_from is None and series.find(f"{_C}xVal") is not None
        labels = _points(series.find(f"{_C}xVal") if scattered else labels_from, epoch)
        for index in sorted({i for _, values in columns for i in values} - set(labels)):
            labels[index] = str(index + 1)  # a chart without labels counts its points
        labels = dict(sorted(labels.items()))
        if tables and tables[-1].labels == labels:
            tables[-1].columns += columns
        else:
            tables.append(ChartTable(corner or ("X value" if scattered else "Category"), labels, columns))
    return tables
