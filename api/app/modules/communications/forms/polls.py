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

"""Counting a poll, and one vote for each person who is signed in."""
import hashlib
from typing import Any

from fastapi import HTTPException

from . import queries
from .... import subscriptions
from ....auth.config import is_demo_mode
from ....auth.sessions import db_user_id
from ....db.rows import Conn


def poll_results(conn: Conn, form_id: int, fields: list[dict[str, Any]]) -> dict:
    total = queries.count_submissions(conn, form_id)
    tallies: dict[str, dict[str, int]] = {}
    labels: dict[str, str] = {}
    for f in fields:
        if f.get("type") in ("radio", "select") and isinstance(f.get("options"), list):
            tallies[f["key"]] = {opt: 0 for opt in f["options"]}
            labels[f["key"]] = str(f.get("label") or f["key"])
    if total > 0 and tallies:
        for r in queries.answer_counts(conn, form_id, list(tallies)):
            counts = tallies.get(r["key"])
            if counts is not None and r["answer"] in counts:
                counts[r["answer"]] = int(r["votes"])
    return {"total_votes": total, "tallies": tallies, "labels": labels}


def voter_key(form_id: int, kind: str, value: str) -> str:
    """Per-poll key that recognises a repeat vote without storing who voted next to the answers."""
    return hashlib.sha256(f"poll:{form_id}:{kind}:{value}".encode()).hexdigest() if value else ""


def _mail_is_configured(conn: Conn) -> bool:
    return subscriptions.get_smtp_config(conn) is not None


def check_voter(conn: Conn, form_id: int, allow_anonymous: bool, user: dict | None) -> tuple[str, str]:
    """Return the (account, verified email) keys for a poll response, refusing a second one. Lock the form row first.

    Without sign-in we cannot tell visitors apart, so polls that accept anonymous responses are informal.
    """
    uid = db_user_id(user)
    email = (user.get("email") or "").strip().lower() if (user and user.get("email_verified")) else ""
    if not allow_anonymous:
        if not user or not uid:
            raise HTTPException(status_code=401, detail="Sign in to vote in this poll")
        if user.get("role") == "applicant" and not email and _mail_is_configured(conn):
            raise HTTPException(status_code=403, detail="Verify your email address under My Account before voting in this poll")
    if not user or not uid or is_demo_mode():
        return "", ""
    user_key = voter_key(form_id, "user", str(uid))
    email_key = voter_key(form_id, "email", email)
    if queries.has_voted(conn, form_id, user_key, email_key):
        raise HTTPException(status_code=409, detail="You have already voted in this poll")
    return user_key, email_key
