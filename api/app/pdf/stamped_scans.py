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

"""Pages that are almost all picture with a little typed text: a scan with a stamp, or a photo with a caption.

Nothing in the file tells the two apart, so what OCR finds in the picture decides.
"""
from __future__ import annotations

from difflib import SequenceMatcher
import re

from .reading_order import layout_order

_SURE = 70.0
_CLEAR_WORDS = 5  # fewer than this are a sign in a photo, or patterns taken for letters
_RUNNING_WORDS = 20  # words in lines of at least four: a map, a plan or a chart has labels, not sentences
_MANY_RUNNING_WORDS = 100  # as many as this are a text, whatever else is on the page
_INK_IN_WORDS = 0.5  # in a scan most of the ink is words; in a drawing it is lines
_INK_BELOW = 150


def without_typed(words: list[dict], typed: list[dict]) -> list[dict]:
    """The recognised words that the page does not already have as text in the same place."""
    def plain(text: str) -> str:
        return re.sub(r"\W", "", text).lower()

    def repeats(word: dict, known: dict) -> bool:
        across = min(word["x1"], known["x1"]) - max(word["x0"], known["x0"])
        down = min(word["y1"], known["y1"]) - max(word["y0"], known["y0"])
        narrower = min(word["x1"] - word["x0"], known["x1"] - known["x0"])
        if down <= 0 or across < narrower * 0.5:
            return False
        return SequenceMatcher(None, plain(word["text"]), plain(known["text"])).ratio() >= 0.7

    return [w for w in words if not any(repeats(w, known) for known in typed)]


def _clear(word: dict) -> bool:
    return word["conf"] >= _SURE and sum(c.isalpha() for c in word["text"]) >= 2


def has_clear_words(words: list[dict]) -> bool:
    """Whether there is enough to be worth adding to the page."""
    return sum(_clear(w) for w in words) >= _CLEAR_WORDS


def dark_pixels(png_path: str, words: list[dict] | None = None) -> int:
    """How much ink the picture has, or how much of it is inside these words."""
    # Imported here: slow to load.
    from PIL import Image, ImageChops, ImageDraw

    with Image.open(png_path) as opened:
        ink = opened.convert("L").point(lambda shade: 255 if shade < _INK_BELOW else 0)
    if words is not None:
        inside = Image.new("L", ink.size, 0)
        draw = ImageDraw.Draw(inside)
        for w in words:
            draw.rectangle((w["x0"] - 4, w["y0"] - 4, w["x1"] + 4, w["y1"] + 4), fill=255)
        ink = ImageChops.multiply(ink, inside)
    return ink.histogram()[255]


def is_scanned_text(words: list[dict], ink_in_words: float) -> bool:
    """Whether these unread words make the picture a scan of a text, and not a photo, map, plan or cover.

    ``ink_in_words`` is the share of the picture's ink that is in words. When unsure, the answer is no.
    """
    in_line = [sum(_clear(w) for w in line) for line in layout_order(words)]
    running = sum(count for count in in_line if count >= 4)
    return running >= _MANY_RUNNING_WORDS or (running >= _RUNNING_WORDS and ink_in_words >= _INK_IN_WORDS)


def turn_picture(png_path: str, degrees: int) -> None:
    # Imported here: slow to load.
    from PIL import Image

    with Image.open(png_path) as opened:
        upright = opened.convert("L").rotate(-degrees, expand=True)
    upright.save(png_path)
