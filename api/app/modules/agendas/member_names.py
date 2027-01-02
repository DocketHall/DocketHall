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

"""The names of council members and presenters in what the public sees.

An account's sign-in name is not published. Proposals and roll calls once recorded it, so older rows still have it.
"""
from __future__ import annotations

import re

from ...people.public_names import ANONYMOUS_NAME, public_author_name
from ...db.rows import Conn
from . import queries

UNNAMED_MEMBER = "Council Member"
_EMAIL_ONLY = re.compile(r"\S+@\S+")


def account_name(first_name: str | None, last_name: str | None) -> str:
    """The name on an account, or "" if there is none that can be published."""
    name = public_author_name(f"{first_name or ''} {last_name or ''}")
    return "" if name == ANONYMOUS_NAME else name


def names_by_sign_in(conn: Conn) -> dict[str, str]:
    """The name of everyone who may be on the council or has proposed an item, or "" if the account has none."""
    names: dict[str, str] = {}
    for row in queries.member_accounts(conn):
        name = account_name(row["first_name"], row["last_name"])
        names[row["sign_in_name"]] = names.get(row["sign_in_name"]) or name
    return names


def _published(names: dict[str, str], recorded: str | None, unnamed: str) -> str:
    text = (recorded or "").strip()
    if text in names or _EMAIL_ONLY.fullmatch(text):
        return names.get(text) or unnamed
    return recorded or ""


def _with_names(names: dict[str, str], item: dict) -> dict:
    shown = dict(item)
    if "presenter" in item:
        shown["presenter"] = _published(names, item["presenter"], "")
    for field in ("minutes_motion_by", "minutes_second_by"):
        if field in item:
            shown[field] = _published(names, item[field], UNNAMED_MEMBER)
    if isinstance(item.get("minutes_roll_call"), list):
        shown["minutes_roll_call"] = [
            {**vote, "member": _published(names, str(vote.get("member") or ""), UNNAMED_MEMBER)}
            for vote in item["minutes_roll_call"] if isinstance(vote, dict)
        ]
    if "motions" in item:
        shown["motions"] = [_with_names(names, motion) for motion in item["motions"]]
    return shown


def with_public_names(conn: Conn, items: list[dict]) -> list[dict]:
    """The same agenda items and their motions, with names where a sign-in name was recorded."""
    names = names_by_sign_in(conn)
    return [_with_names(names, item) for item in items]
