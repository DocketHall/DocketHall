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

"""A post's text without its formatting marks, for an email."""
from __future__ import annotations

import re

_PICTURE = re.compile(r"!\[([^\[\]]*)\]\([^()\s]+\)")
_LINK = re.compile(r"\[([^\[\]]+)\]\(([^()\s]+)\)")
_COLOR_OR_LANGUAGE = re.compile(r"\{/?(?:color|lang)(?::[#a-zA-Z0-9-]+)?\}")
_LINE_START = re.compile(r"^[ \t]*(?:#{1,6}[ \t]+|#{2,6}(?=[^\s#])|>[ \t]?)", re.MULTILINE)
_RULE = re.compile(r"^[ \t]*([-*_])\1{2,}[ \t]*$", re.MULTILINE)
_BOLD = re.compile(r"\*\*([^*\n]+)\*\*")
_ITALIC = re.compile(r"\*([^*\n]+)\*")
_CODE = re.compile(r"`([^`\n]+)`")
_BLANK_LINES = re.compile(r"\n[ \t]*\n\s*")


def _spelled_out(link: re.Match) -> str:
    """The words of a link, with its address when it works outside the website."""
    words, address = link.groups()
    return f"{words} ({address})" if address.lower().startswith(("http://", "https://")) else words


def plain_text(formatted: str) -> str:
    text = formatted.replace("\r\n", "\n")
    text = _LINK.sub(_spelled_out, _PICTURE.sub(r"\1", text))
    text = _LINE_START.sub("", _COLOR_OR_LANGUAGE.sub("", text))
    text = _RULE.sub("", text)
    for marks in (_BOLD, _ITALIC, _CODE):
        text = marks.sub(r"\1", text)
    return _BLANK_LINES.sub("\n\n", text).strip()
