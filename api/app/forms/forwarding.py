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

"""The addresses a form sends its answers to, typed as one line of text."""
import re

from ..blog_utils import validate_optional_email

_MAX_FORWARD_EMAILS = 10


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
