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


_UNTRUSTED_CLOSE_TAG_RE = re.compile(r"</\s*untrusted_document_content\s*>", re.IGNORECASE)
_UNTRUSTED_OPEN_TAG_RE = re.compile(r"<\s*untrusted_document_content\s*>", re.IGNORECASE)


def wrap_untrusted(text: object) -> str:
    """Wrap untrusted citizen-submitted or external text in prompt-injection delimiters."""
    raw = str(text or "")
    if not raw:
        return ""
    safe = _UNTRUSTED_CLOSE_TAG_RE.sub("[/untrusted_document_content]", raw)
    safe = _UNTRUSTED_OPEN_TAG_RE.sub("[untrusted_document_content]", safe)
    return f"<untrusted_document_content>\n{safe}\n</untrusted_document_content>"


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
