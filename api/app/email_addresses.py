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

"""Checks on email addresses that people type: one, or a list to forward to."""
from __future__ import annotations

import re

from fastapi import HTTPException

_MAX_FORWARD_EMAILS = 10
_STRICT_EMAIL_RE = re.compile(r"^[^@\s,;<>\"'\\]+@[^@\s,;<>\"'\\]+\.[^@\s,;<>\"'\\]+$")


def validate_optional_email(raw: str) -> str:
    """Validate an optional single email address, rejecting control chars and multiple addresses."""
    val = raw or ""
    if any(ord(c) < 32 or c == "\x7f" for c in val):
        raise ValueError("Email address contains invalid characters")
    clean = val.strip()
    if not clean:
        return ""
    if len(clean) > 254 or not _STRICT_EMAIL_RE.match(clean):
        raise ValueError("Please enter a valid email address")
    local, domain = clean.split("@", 1)
    if (
        ".." in clean
        or local.startswith(".")
        or local.endswith(".")
        or domain.startswith(".")
        or domain.endswith(".")
    ):
        raise ValueError("Please enter a valid email address")
    return clean


def validate_email_field(value: str | None) -> str | None:
    """`validate_optional_email` for a request model: `field_validator("email")(validate_email_field)`."""
    return None if value is None else validate_optional_email(value)


def checked_email(raw: str, detail: str = "Invalid email address") -> str:
    """`validate_optional_email` for a route: refuse with a 400 that says `detail`."""
    try:
        return validate_optional_email(raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=detail) from exc


def parse_and_validate_forward_emails(raw: str, *, strict: bool = True) -> list[str]:
    text = raw or ""
    if any((ord(c) < 32 and c != "\n") or c == "\x7f" for c in text):
        if strict:
            raise ValueError("Forwarding emails contain invalid control characters")
        return []
    tokens = [tok.strip() for tok in re.split(r"[,;\n]+", text) if tok.strip()]
    if strict and len(tokens) > _MAX_FORWARD_EMAILS:
        raise ValueError(f"Forwarding emails may contain at most {_MAX_FORWARD_EMAILS} addresses")
    cleaned: list[str] = []
    seen: set[str] = set()
    for tok in tokens:
        try:
            valid = validate_optional_email(tok)
        except ValueError:
            if strict:
                raise
            continue
        if valid and valid.lower() not in seen:
            seen.add(valid.lower())
            cleaned.append(valid)
            if len(cleaned) >= _MAX_FORWARD_EMAILS:
                break
    return cleaned


def normalize_forward_emails(raw: str) -> str:
    return ", ".join(parse_and_validate_forward_emails(raw, strict=True))
