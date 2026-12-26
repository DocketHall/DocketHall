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

from bisect import bisect_left, bisect_right, insort

# More than a page has lines. Only a file made to keep the server busy has more, and it is then read straight across.
_MOST_CUTS = 300


def _rows_of(words: list[dict]) -> list[list[dict]]:
    """Words side by side, each compared with the one before it, because a scan is seldom quite straight."""
    rows: list[list[dict]] = []
    reach = max(w["y1"] - w["y0"] for w in words) / 2  # no word joins a line farther away than this
    ends: list[tuple[float, int]] = []  # the middle of the last word of each line, from the top, and the line's number
    for word in sorted(words, key=lambda w: (w["x0"], w["y0"])):
        middle = (word["y0"] + word["y1"]) / 2
        near = ends[bisect_left(ends, (middle - reach, 0)):bisect_right(ends, (middle + reach, len(rows)))]
        close = [
            (abs(middle - end), number) for end, number in near
            if abs(middle - end) <= max(word["y1"] - word["y0"], rows[number][-1]["y1"] - rows[number][-1]["y0"]) * 0.5
        ]
        if close:
            _, number = min(close)
            last = rows[number][-1]
            ends.remove(((last["y0"] + last["y1"]) / 2, number))
            rows[number].append(word)
        else:
            number = len(rows)
            rows.append([word])
        insort(ends, (middle, number))
    return sorted(rows, key=lambda row: sum(w["y0"] + w["y1"] for w in row) / len(row))


def _widest_gap(words: list[dict], lo: str, hi: str) -> tuple[float, list[dict], list[dict]]:
    """The size of the widest strip along one axis that no word touches, and the words on either side of it."""
    ordered = sorted(words, key=lambda w: w[lo])
    size, cut = 0.0, 0
    reach = ordered[0][hi]
    for place, word in enumerate(ordered):
        gap = word[lo] - reach
        if gap > size:  # harmless: when two gaps are exactly as wide, neither is the better place to cut
            size, cut = gap, place
        reach = max(reach, word[hi])
    return size, ordered[:cut], ordered[cut:]


def _is_running_text(words: list[dict]) -> bool:
    lengths = sorted(len(row) for row in _rows_of(words))
    return len(lengths) >= 2 and lengths[len(lengths) // 2] >= 4


def _parts(words: list[dict]) -> tuple[list[dict], list[dict]] | None:
    """The two parts of a region to read one after the other, or None when it is read as it is."""
    heights = sorted(w["y1"] - w["y0"] for w in words)
    height = max(1.0, heights[len(heights) // 2])
    gap, left, right = _widest_gap(words, "x0", "x1")
    if gap > height * 1.2 and _is_running_text(left) and _is_running_text(right):
        return left, right
    gap, top, bottom = _widest_gap(words, "y0", "y1")
    return (top, bottom) if gap > height * 0.6 else None


def layout_order(words: list[dict]) -> list[list[dict]]:
    """Group positioned words into lines in reading order, by cutting the page in two again and again.

    A region is read as two columns only when both sides hold running text, so that the
    cells of a table stay together as rows.
    """
    lines: list[list[dict]] = []
    waiting = [words] if words else []  # the next region to read is last
    cuts = 0
    while waiting:
        region = waiting.pop()
        if cuts < _MOST_CUTS and (parts := _parts(region)):
            waiting += reversed(parts)
            cuts += 1
        else:
            lines += _rows_of(region)
    return lines
