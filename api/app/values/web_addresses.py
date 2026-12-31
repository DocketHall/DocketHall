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
"""The one rule for a web address that staff type in and the site then shows as a link."""
import re
from urllib.parse import urlsplit

from .field_errors import field_error

_NEVER_IN_ONE = re.compile(r"[\s\x00-\x1f\x7f\\]|%5c", re.IGNORECASE)


def is_web_address(text: str, *, or_page: bool = False) -> bool:
    """Whether ``text`` is an http(s) address, or with ``or_page`` also a page of this site, such as ``/permits``.

    Browsers read ``//host`` and ``/\\host`` as another site, and drop line breaks inside an address.
    """
    if _NEVER_IN_ONE.search(text):
        return False
    try:
        parts = urlsplit(text)
        has_host = bool(parts.hostname)
    except ValueError:  # such as http://[x
        return False
    if or_page and text.startswith("/"):
        return not text.startswith("//")
    return parts.scheme in ("http", "https") and has_host


def web_address(raw: str | None, field: str, *, or_page: bool = False) -> str:
    """The address without spaces around it, or "". The refusal is shown beside ``field``."""
    text = (raw or "").strip(" ")
    if text and not is_web_address(text, or_page=or_page):
        raise field_error(
            "Enter a web address that starts with https:// or http://" + (", or a page of this site that starts with /" if or_page else ""),
            field,
        )
    return text
