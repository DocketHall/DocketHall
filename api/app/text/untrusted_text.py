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

"""Text that someone outside wrote: marked before an AI model reads it, and cleaned before it is saved."""
import re
from typing import Any


# A model may take anything close to a marker for one: with spaces, attributes, invisible characters or no end.
_UNSEEN = "[\u00ad\u034f\u061c\u180e\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufe00-\ufe0f\ufeff]"
_GAP = rf"(?:[\s_\-]|{_UNSEEN}){{0,20}}"
_MARKER_RE = re.compile(
    rf"[<\uff1c\ufe64\u2039\u3008]{_GAP}(?P<slash>[/\\\uff0f\u2044\u2215]?){_GAP}"
    + _GAP.join(f"{_UNSEEN}{{0,20}}".join(word) for word in ("untrusted", "document", "content"))
    + r"(?:[^<>\uff1e\n]{0,200}[>\uff1e\ufe65\u203a\u3009])?",
    re.IGNORECASE,
)


def without_markers(text: str) -> str:
    """Text in which nothing passes for the marks that ``wrap_untrusted`` puts around it."""
    return _MARKER_RE.sub(lambda found: f"[{'/' if found['slash'] else ''}untrusted_document_content]", text)


def wrap_untrusted(text: object) -> str:
    """Wrap untrusted citizen-submitted or external text in prompt-injection delimiters."""
    raw = str(text or "")
    if not raw:
        return ""
    return f"<untrusted_document_content>\n{without_markers(raw)}\n</untrusted_document_content>"


# PostgreSQL holds no NUL, and half of a surrogate pair cannot be written as UTF-8.
_UNSTORABLE_RE = re.compile("[\x00\ud800-\udfff]")


def storable_text(text: str) -> str:
    """Text read from a file, with a replacement mark for each character that cannot be saved."""
    return _UNSTORABLE_RE.sub("\ufffd", text)


def storable(value: Any) -> Any:
    """The same for every text in what a separate process read from a file."""
    if isinstance(value, str):
        return storable_text(value)
    if isinstance(value, list):
        return [storable(item) for item in value]
    if isinstance(value, dict):
        return {key: storable(item) for key, item in value.items()}
    return value
