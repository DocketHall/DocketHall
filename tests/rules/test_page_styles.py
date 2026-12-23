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

"""Styles written inside the pages."""

import re

from tests.support.paths import REPO

WEB = REPO / "web"
PAGES = [p for p in (WEB / "src").rglob("*.jsx") if "__tests__" not in p.parts]
# Lower this when you remove some. Never raise it: use a class from web/styles/, or add one there.
MOST_INLINE_STYLES = 3_691

_PIXEL_TEXT = re.compile(r"fontSize:\s*['\"]?[0-9.]+(?:px)?['\"]?\s*[,}]|font-size:\s*[0-9.]+(?:px|pt)")


def test_inline_styles_only_get_fewer():
    count = sum(page.read_text(encoding="utf-8").count("style={{") for page in PAGES)
    assert count <= MOST_INLINE_STYLES, f"{count - MOST_INLINE_STYLES} more than before: use a class from web/styles/"


def test_text_grows_with_the_readers_browser_setting():
    """A size in pixels ignores a larger text size chosen in the browser; `rem` follows it. 16 pixels are 1rem."""
    files = PAGES + sorted((WEB / "styles").glob("*.css")) + [WEB / "app.css"]
    fixed = [
        f"{file.relative_to(WEB)}: {found.group()}"
        for file in files
        for found in _PIXEL_TEXT.finditer(file.read_text(encoding="utf-8"))
    ]
    assert fixed == []
