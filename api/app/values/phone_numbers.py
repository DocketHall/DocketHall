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

"""Checks on phone numbers: one that a person gives for themselves, and one that the city publishes."""
from __future__ import annotations

import re

_EXTENSION_RE = re.compile(r"\s*(?:ext\.?|extension|x)\s*\d{1,8}\s*$", re.IGNORECASE)
_ALLOWED_RE = re.compile(r"^[0-9 +().\-/]+$")
PHONE_ERROR = "Enter a phone number, such as 651-555-0100, or leave it empty"


def validate_optional_phone(raw: str) -> str:
    """An optional phone number as a person would write it, trimmed and otherwise unchanged.

    Any usual punctuation and an extension are accepted. What is refused is text that cannot be
    dialed ("call me", "x"), because a number is often the only way staff can answer a request.
    """
    clean = (raw or "").strip()
    if not clean:
        return ""
    number = _EXTENSION_RE.sub("", clean)
    digits = sum(ch.isdigit() for ch in number)
    if not _ALLOWED_RE.match(number) or not 7 <= digits <= 15:
        raise ValueError(PHONE_ERROR)
    return clean


def validate_listed_phone(raw: str) -> str:
    """An optional number the city publishes. It may be short, such as 911, or spelled, such as 555-FOR-HELP."""
    clean = (raw or "").strip()
    if clean and sum(ch.isdigit() for ch in clean) < 3:
        raise ValueError(PHONE_ERROR)
    return clean
