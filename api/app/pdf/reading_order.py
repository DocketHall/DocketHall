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

"""The order in which to read words placed on a page."""
from __future__ import annotations


def _rows_of(words: list[dict]) -> list[list[dict]]:
    """Words side by side, each compared with the one before it, because a scan is seldom quite straight."""
    rows: list[list[dict]] = []
    for word in sorted(words, key=lambda w: (w["x0"], w["y0"])):
        best, least = None, 0.0
        for row in rows:
            last = row[-1]
            apart = abs(word["y0"] + word["y1"] - last["y0"] - last["y1"]) / 2
            near = max(word["y1"] - word["y0"], last["y1"] - last["y0"]) * 0.5
            if apart <= near and (best is None or apart < least):
                best, least = row, apart
        if best is None:
            rows.append([word])
        else:
            best.append(word)
    return sorted(rows, key=lambda row: sum(w["y0"] + w["y1"] for w in row) / len(row))


def _widest_gap(words: list[dict], lo: str, hi: str) -> tuple[float, float]:
    """(size, middle) of the widest strip along one axis that no word touches."""
    best = (0.0, 0.0)
    reach = None
    for word in sorted(words, key=lambda w: w[lo]):
        if reach is not None and word[lo] - reach > best[0]:
            best = (word[lo] - reach, (word[lo] + reach) / 2)
        reach = word[hi] if reach is None else max(reach, word[hi])
    return best


def layout_order(words: list[dict], depth: int = 0) -> list[list[dict]]:
    """Group positioned words into lines in reading order (a recursive XY cut).

    A region is read as two columns only when both sides hold running text, so that the
    cells of a table stay together as rows.
    """
    if not words:
        return []
    heights = sorted(w["y1"] - w["y0"] for w in words)
    height = max(1.0, heights[len(heights) // 2])
    if depth < 24:
        gap, middle = _widest_gap(words, "x0", "x1")
        if gap > height * 1.2:
            left = [w for w in words if w["x0"] < middle]
            right = [w for w in words if w["x0"] >= middle]
            sides = [_rows_of(left), _rows_of(right)]
            if all(len(rows) >= 2 and sorted(len(r) for r in rows)[len(rows) // 2] >= 4 for rows in sides):
                return layout_order(left, depth + 1) + layout_order(right, depth + 1)
        gap, middle = _widest_gap(words, "y0", "y1")
        if gap > height * 0.6:
            top = [w for w in words if w["y0"] < middle]
            bottom = [w for w in words if w["y0"] >= middle]
            return layout_order(top, depth + 1) + layout_order(bottom, depth + 1)
    return _rows_of(words)
