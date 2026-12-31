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

"""Email addresses typed in one box, separated by commas."""
from fastapi import HTTPException

from ..values.email_addresses import validate_optional_email


_MAX_NOTIFICATION_RECIPIENTS = 25


def parse_and_validate_email_list(raw: str, *, field_label: str, max_count: int = _MAX_NOTIFICATION_RECIPIENTS) -> list[str]:
    if any(ord(c) < 32 or c == "\x7f" for c in (raw or "")):
        raise HTTPException(status_code=400, detail=f"{field_label} contains invalid characters")
    emails = [e.strip() for e in (raw or "").split(",") if e.strip()]
    if len(emails) > max_count:
        raise HTTPException(status_code=400, detail=f"{field_label} may contain at most {max_count} email addresses")
    for em in emails:
        try:
            validate_optional_email(em)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=f"Invalid email address in {field_label}") from exc
    return emails
