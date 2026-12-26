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

"""Marks on a scanned page that the first reading passed over, such as a lone digit in a table cell."""
from __future__ import annotations

from collections.abc import Callable
import logging
from pathlib import Path
import re

logger = logging.getLogger(__name__)

_INK_BELOW = 150  # how dark a pixel is that counts as ink
_SHRINK = 4  # the page is searched at this fraction of its size
_ANY_INK = re.compile(rb"[\x00-\xef]+")  # a shrunk pixel that held at least one pixel of ink
_LEAST_CONFIDENCE = 60.0  # a second reading that is less sure than this is a guess
_LONE_LETTER_CONFIDENCE = 90.0  # what is left of a table rule reads as a letter such as I
_MOST_MARKS = 400  # a page with more is a picture, not a page of cells

Box = tuple[float, float, float, float]


def _ink_regions(image) -> list[Box]:
    """The boxes around separate areas of ink, in pixels of the image."""
    small = image.point(lambda shade: 0 if shade < _INK_BELOW else 255).reduce(_SHRINK)
    width, height = small.size
    data = small.tobytes()
    runs: list[tuple[int, int, int]] = []
    touching: list[list[int]] = []  # for each run, all the runs of the same area; they share one list
    above: list[int] = []
    for y in range(height):
        row: list[int] = []
        waiting = 0
        for match in _ANY_INK.finditer(data, y * width, (y + 1) * width):
            start, end = match.start() - y * width, match.end() - y * width
            number = len(runs)
            runs.append((y, start, end))
            touching.append([number])
            row.append(number)
            while waiting < len(above) and runs[above[waiting]][2] < start:
                waiting += 1
            for other in above[waiting:]:
                if runs[other][1] > end:
                    break
                if touching[other] is not touching[number]:
                    fewer, more = sorted((touching[other], touching[number]), key=len)
                    more += fewer
                    for run in fewer:
                        touching[run] = more
        above = row
    boxes: dict[int, list[int]] = {}
    for number, (y, start, end) in enumerate(runs):
        box = boxes.setdefault(id(touching[number]), [start, y, end, y])
        box[0], box[2], box[3] = min(box[0], start), max(box[2], end), y + 1
    return [(b[0] * _SHRINK, b[1] * _SHRINK, b[2] * _SHRINK, b[3] * _SHRINK) for b in boxes.values()]


def _typical_height(words: list[dict]) -> float:
    heights = sorted(w["y1"] - w["y0"] for w in words)
    return max(8.0, heights[len(heights) // 2])


def unread_marks(png_path: str, words: list[dict]) -> list[Box]:
    """Ink about the size of the words that were read, beside one of them, and in none of them."""
    # Imported here: slow to load.
    from PIL import Image, ImageDraw

    if not words:
        return []
    with Image.open(png_path) as opened:
        image = opened.convert("L")
    draw = ImageDraw.Draw(image)
    for w in words:
        draw.rectangle((w["x0"] - 4, w["y0"] - 4, w["x1"] + 4, w["y1"] + 4), fill=255)
    height = _typical_height(words)
    regions = _ink_regions(image)
    pictures = [r for r in regions if r[3] - r[1] > height * 4 and r[2] - r[0] > height * 4]

    def is_edge_of(word: dict, x0: float, x1: float) -> bool:
        """The box around a word is sometimes a little too narrow for it."""
        return x1 - x0 < height and min(abs(x0 - word["x1"]), abs(word["x0"] - x1)) < height * 0.2

    marks = []
    for x0, y0, x1, y1 in regions:
        beside = [w for w in words if w["y0"] <= (y0 + y1) / 2 <= w["y1"]]
        if (
            beside
            and height * 0.5 <= y1 - y0 <= height * 2
            and x1 - x0 >= height * 0.15
            and not any(is_edge_of(w, x0, x1) for w in beside)
            and not any(p[0] <= x0 and x1 <= p[2] and p[1] <= y0 and y1 <= p[3] for p in pictures)
        ):
            marks.append((x0, y0, x1, y1))
    return marks if len(marks) <= _MOST_MARKS else []


def _shared(word: dict, box: Box) -> float:
    """How much of the smaller of the two the other one covers."""
    wide = max(0.0, min(word["x1"], box[2]) - max(word["x0"], box[0]))
    high = max(0.0, min(word["y1"], box[3]) - max(word["y0"], box[1]))
    smaller = min((word["x1"] - word["x0"]) * (word["y1"] - word["y0"]), (box[2] - box[0]) * (box[3] - box[1]))
    return wide * high / max(1.0, smaller)


def _is_sure(word: dict) -> bool:
    lone_letter = len(word["text"]) == 1 and word["text"].isalpha()
    return any(c.isalnum() for c in word["text"]) and word["conf"] >= (_LONE_LETTER_CONFIDENCE if lone_letter else _LEAST_CONFIDENCE)


def _words_for_marks(second: list[dict], words: list[dict], marks: list[Box]) -> list[dict]:
    """The words of a second reading that sit on a mark and do not repeat a word of the first."""
    height = _typical_height(words)
    return [
        w for w in second
        if _is_sure(w)
        and w["y1"] - w["y0"] <= height * 2
        and any(_shared(w, mark) >= 0.5 for mark in marks)
        and not any(_shared(w, (known["x0"], known["y0"], known["x1"], known["y1"])) >= 0.2 for known in words)
    ]


def _cells(marks: list[Box], height: float) -> list[Box]:
    """Marks that stand close together on a line, joined into one."""
    cells: list[Box] = []
    for mark in sorted(marks):
        for number, cell in enumerate(cells):
            level = min(mark[3], cell[3]) - max(mark[1], cell[1]) > 0.3 * min(mark[3] - mark[1], cell[3] - cell[1])
            if level and mark[0] - cell[2] < height * 0.8:
                cells[number] = (cell[0], min(cell[1], mark[1]), max(cell[2], mark[2]), max(cell[3], mark[3]))
                break
        else:
            cells.append(mark)
    return cells


def _read_cells(png_path: str, marks: list[Box], height: float, read: Callable[[str], list[dict]]) -> list[dict]:
    """Read the marks by themselves, one below the other on a sheet of their own, and put the words back in place."""
    # Imported here: slow to load.
    from PIL import Image

    cells = _cells(marks, height)
    around, margin, gap = int(height * 0.4), int(height * 2), int(height)
    with Image.open(png_path) as opened:
        page = opened.convert("L")
    corners = [(max(0, int(c[0]) - around), max(0, int(c[1]) - around)) for c in cells]
    cuts = [
        page.crop((left, up, min(page.width, int(c[2]) + around), min(page.height, int(c[3]) + around)))
        for c, (left, up) in zip(cells, corners, strict=True)
    ]
    sheet = Image.new("L", (max(c.width for c in cuts) + margin * 2, sum(c.height + gap for c in cuts) + margin * 2), 255)
    places: list[tuple[int, int, int, int]] = []
    top = margin
    for (left, up), cut in zip(corners, cuts, strict=True):
        sheet.paste(cut, (margin, top))
        places.append((top, top + cut.height, left - margin, up - top))
        top += cut.height + gap
    sheet_path = f"{png_path}.cells.png"
    try:
        sheet.save(sheet_path)
        words = read(sheet_path)
    finally:
        Path(sheet_path).unlink(missing_ok=True)
    return [
        {**w, "x0": w["x0"] + right, "x1": w["x1"] + right, "y0": w["y0"] + down, "y1": w["y1"] + down}
        for w in words
        for start, end, right, down in places
        if start <= (w["y0"] + w["y1"]) / 2 <= end
    ]


def look_again(png_path: str, words: list[dict], read: Callable[[str], list[dict]]) -> tuple[list[dict], bool]:
    """More words for a page that has marks nobody read, and whether some marks stay unread.

    ``read`` reads an image as one block of text. That finds the short cells of a table, which the usual reading of a
    page drops. Marks that are still unread are then read by themselves. A page without such marks costs no reading.
    """
    try:
        marks = unread_marks(png_path, words)
        found = _words_for_marks(read(png_path), words, marks) if marks else []
        if found:
            marks = unread_marks(png_path, words + found)
        if marks:
            cells = _read_cells(png_path, marks, _typical_height(words), read)
            found += _words_for_marks(cells, words + found, marks)
            marks = unread_marks(png_path, words + found)
        return found, bool(marks)
    except (OSError, ValueError):
        logger.warning("Could not look again at a scanned page", exc_info=True)
        return [], False
