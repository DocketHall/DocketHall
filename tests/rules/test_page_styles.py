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
from tests.support.web_source import MARKUP, source_files

WEB = REPO / "web"
PAGES = [p for p in source_files(suffixes=MARKUP) if "__tests__" not in p.parts]
# Lower this when you remove some. Never raise it: use a class from web/styles/, or add one there.
MOST_INLINE_STYLES = 98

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


# The stylesheets the pages' own classes live in: shared looks, and one file for each area of the app.
_STYLES = WEB / "styles"
_NAMED = [_STYLES / "patterns.css", _STYLES / "shared-ui.css", *sorted(_STYLES.glob("area-*.css"))]
_FONT_SCALE = {".75rem", ".8rem", ".85rem", ".9rem", "1rem", "1.1rem", "1.25rem", "1.5rem", "2rem", "inherit"}
_SPACE_SCALE = {"0", ".25rem", ".5rem", ".75rem", "1rem", "1.25rem", "1.5rem", "2rem", "-.25rem", "auto",
                # hairlines, and a few fixed measurements of particular layouts
                "1px", "2px", "2.15rem", "5rem", "64px", "56.25%"}
_RAW_COLOR = re.compile(r"#[0-9a-fA-F]{3,8}\b|rgba?\(|var\(--cd-(?:slate|blue|amber|red|green|white|navy|steel)")


def _rules(path):
    return re.sub(r"/\*.*?\*/", "", path.read_text(encoding="utf-8"), flags=re.DOTALL)


def test_pages_use_named_classes_not_one_per_style():
    """`u-mt-1rem` and the like are styles written inside the page under another name."""
    used = [str(page.relative_to(WEB)) for page in PAGES if re.search(r"(?<![\w-])u-[a-z]", page.read_text("utf-8"))]
    assert used == []


def test_named_classes_need_no_important():
    assert [path.name for path in _NAMED if "!important" in _rules(path)] == []


def test_named_classes_take_their_colors_by_meaning():
    """shared-ui.css says which shade each --ui- name is; nothing else picks a shade."""
    raw = [path.name for path in _NAMED if path.name != "shared-ui.css" and _RAW_COLOR.search(_rules(path))]
    assert raw == []


def test_named_classes_stay_on_the_size_and_spacing_scales():
    off = []
    for path in _NAMED:
        for prop, value in re.findall(r"[{;\s]([a-z-]+):\s*([^;{}]+)", _rules(path)):
            off_font = prop == "font-size" and value.strip() not in _FONT_SCALE
            off_space = prop.startswith(("margin", "padding", "gap")) and not set(value.split()) <= _SPACE_SCALE
            if off_font or off_space:
                off.append(f"{path.name}: {prop}: {value}")
    assert off == []


def test_no_two_named_classes_look_the_same():
    """Two names for one look drift apart: use the one that is there, or share it through patterns.css.

    A class with several rules (a variant of a base, say) is more than its one declaration, so it is left out.
    """
    css = "".join(_rules(path) for path in _NAMED)
    same = {}
    for name, body in re.findall(r"(?m)^\.([\w-]+) \{([^{}]*)\}", css):
        if len(re.findall(rf"\.{name}(?![\w-])", css)) == 1:
            declared = tuple(sorted(filter(None, (part.strip() for part in body.split(";")))))
            same.setdefault(declared, []).append(name)
    assert [names for names in same.values() if len(names) > 1] == []
