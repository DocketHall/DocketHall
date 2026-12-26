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

"""Which pages of a PDF are mostly picture, for the checks and for OCR.

This file must not import the application: the programs that read untrusted files load it.
"""
from typing import Any

_FULL_PAGE = 0.85  # how much of a page a scanned sheet covers
# Room for a "received" stamp and the line that a court or county adds when a paper is filed
_MOST_TYPED_CHARS = 250


def is_mostly_picture(page: Any, share: float = 0.4) -> bool:
    area = abs(page.rect.width * page.rect.height) or 1
    boxes = [info["bbox"] for info in page.get_image_info()]
    return sum(abs((x1 - x0) * (y1 - y0)) for x0, y0, x1, y1 in boxes) / area > share


def is_picture_with_typing(page: Any, chars: int) -> bool:
    """Whether the page is almost all picture and has only a few lines of text, as a stamped scan does."""
    return 0 < chars < _MOST_TYPED_CHARS and is_mostly_picture(page, _FULL_PAGE)
