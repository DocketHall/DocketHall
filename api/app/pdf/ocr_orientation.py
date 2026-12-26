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

"""Whether a scanned page is sideways or upside down. Tesseract reads such a page as nonsense."""
from __future__ import annotations

import re
import subprocess

_CHECK_ORIENTATION_BELOW = 80.0  # a page read this badly may be lying on its side
_MIN_ORIENTATION_CONFIDENCE = 2.0


def looks_turned(read: list[dict], words: list[dict]) -> bool:
    """Whether what was read is doubtful enough to ask. ``words`` are those of ``read`` that are not noise."""
    # Sideways lines can be read well but come out in the wrong order: their word boxes are tall
    long_words = [w for w in words if len(w["text"]) >= 4]
    return bool(read) and (
        not words
        or sum(w["conf"] for w in words) / len(words) < _CHECK_ORIENTATION_BELOW
        or sum(w["y1"] - w["y0"] > w["x1"] - w["x0"] for w in long_words) * 2 > len(long_words)
    )


def turned_by(png_path: str, timeout: float, env: dict[str, str]) -> int:
    """The degrees to turn the page image clockwise so that it is upright, as far as tesseract can tell."""
    try:
        proc = subprocess.run(  # noqa: S603 - fixed arguments and a page image we made; no shell
            ["tesseract", png_path, "stdout", "--psm", "0"],  # noqa: S607 - found on PATH, where the image installs it
            capture_output=True, text=True, timeout=max(1.0, timeout), env=env, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return 0
    found = dict(re.findall(r"^(Rotate|Orientation confidence): ([\d.]+)", proc.stdout or "", re.MULTILINE))
    sure = float(found.get("Orientation confidence", 0)) >= _MIN_ORIENTATION_CONFIDENCE
    return int(float(found.get("Rotate", 0))) if sure else 0
