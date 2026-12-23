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

"""Marking text that someone outside wrote, before an AI model reads it."""
import re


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
