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

"""Answers about the person filling in a custom form: their name, email, phone number and address.

A city's own forms and its permit applications share these kinds of question.
"""
from __future__ import annotations

from typing import Any

from ..values.email_addresses import validate_optional_email
from ..values.phone_numbers import validate_optional_phone

CONTACT_KINDS = ("name", "email", "phone", "address")
_MAX_LENGTH = {"name": 160, "email": 254, "phone": 60, "address": 300}


def check_contact_answer(kind: str, answer: Any) -> None:
    """Refuse, with a ValueError fit to show, an answer that does not suit a contact question. Empty is accepted."""
    if kind not in CONTACT_KINDS or answer is None:
        return
    if not isinstance(answer, str):
        raise ValueError("This value is not valid")
    if len(answer.strip()) > _MAX_LENGTH[kind]:
        raise ValueError(f"Use {_MAX_LENGTH[kind]} characters or fewer")
    if kind == "email":
        validate_optional_email(answer)
    elif kind == "phone":
        validate_optional_phone(answer)
