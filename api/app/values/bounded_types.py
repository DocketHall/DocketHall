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

"""Field types for request models. Each limits the length, and those for contact details also check the form."""

from __future__ import annotations

import json
from datetime import date
from typing import Annotated, Any

from pydantic import AfterValidator, BeforeValidator, Field, StringConstraints

from .dates import read_date
from .email_addresses import validate_optional_email
from .money import cents_above_zero, cents_or_zero
from .phone_numbers import validate_listed_phone, validate_optional_phone

ShortStr = Annotated[str, Field(max_length=128)]
NameStr = Annotated[str, Field(max_length=256)]
TitleStr = Annotated[str, Field(max_length=512)]
UrlStr = Annotated[str, Field(max_length=2048)]
TextStr = Annotated[str, Field(max_length=10_000)]
LongTextStr = Annotated[str, Field(max_length=100_000)]

# Text that must be there: spaces around it are dropped, and only spaces is nothing. Give the length beside it, as in
# `name: RequiredText = Field(..., max_length=200)`. In a change it is `RequiredText | None`: left out, but not blanked.
RequiredText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]

# The browser stops at the same lengths: web/src/core/contactLimits.ts, compared by tests/rules/test_input_rules.py.
EMAIL_LENGTH = 254
PHONE_LENGTH = 60

# One address or number, trimmed. "" is accepted: whether one is needed is for each form to say.
Email = Annotated[str, Field(max_length=EMAIL_LENGTH), AfterValidator(validate_optional_email)]
Phone = Annotated[str, Field(max_length=PHONE_LENGTH), AfterValidator(validate_optional_phone)]
# A number the city publishes, which may be 911. A resident's may not.
ListedPhone = Annotated[str, Field(max_length=PHONE_LENGTH), AfterValidator(validate_listed_phone)]

# A day from a date box. A year such as 0026 is a slip of the keyboard.
TypedDay = Annotated[date, AfterValidator(lambda day: read_date(day.isoformat()))]

# A dollar amount above zero, sent as typed ("$1,234.50") or as a number, and kept as whole cents.
TypedCents = Annotated[int, BeforeValidator(cents_above_zero)]

# The same where nothing may be charged: "" is 0. A whole number is cents, as a program sends it.
TypedCentsOrZero = Annotated[int, BeforeValidator(cents_or_zero)]

BoundedStrList = Annotated[list[ShortStr], Field(max_length=100)]
BoundedUrlList = Annotated[list[UrlStr], Field(max_length=100)]

_MAX_JSONB_BYTES = 64 * 1024
_MAX_JSONB_DEPTH = 8
_MAX_JSONB_KEYS = 100


def _check_json_depth(obj: Any, max_depth: int, _depth: int = 0) -> None:
    if _depth > max_depth:
        raise ValueError(f"JSON payload exceeds maximum nesting depth of {max_depth}")
    if isinstance(obj, dict):
        for v in obj.values():
            _check_json_depth(v, max_depth, _depth + 1)
    elif isinstance(obj, list):
        for item in obj:
            _check_json_depth(item, max_depth, _depth + 1)


def validate_jsonb_payload(
    val: Any,
    *,
    max_bytes: int = _MAX_JSONB_BYTES,
    max_depth: int = _MAX_JSONB_DEPTH,
    max_keys: int = _MAX_JSONB_KEYS,
) -> Any:
    if val is None:
        return None
    if isinstance(val, dict) and len(val) > max_keys:
        raise ValueError(f"JSON object exceeds maximum of {max_keys} keys")
    _check_json_depth(val, max_depth)
    try:
        encoded = json.dumps(val, separators=(",", ":")).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ValueError("Payload must be valid JSON") from exc
    if len(encoded) > max_bytes:
        raise ValueError(f"JSON payload exceeds maximum size of {max_bytes} bytes")
    return val
