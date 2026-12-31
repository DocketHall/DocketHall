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

"""Platform-wide administration and compliance audit log."""
from contextvars import ContextVar, Token
import logging
import re
from datetime import datetime

from psycopg import sql

from .names import ENTRIES, OLD_TARGETS, SHOWN_WORDS
from ..values.civic_time import city_timezone
from ..values.dates import moment_in_words
from ..db import pool
from ..db.rows import Conn, Row
from ..text.search_words import each_word

logger = logging.getLogger(__name__)

_TARGET_TYPE_RE = re.compile(r"^[a-z0-9_.-]{1,64}$")
# How the request being handled signed in, when that belongs in its audit entries. A holder and not the text itself: sign-in
# runs in a worker thread with a copy of the context, where a new value would be lost but a changed holder is seen.
_auth_note: ContextVar[list[str] | None] = ContextVar("audit_auth_note", default=None)


def start_audit_auth_note() -> Token[list[str] | None]:
    """Begin a request that has no note yet. Give the result to `reset_audit_auth_note` when it ends."""
    return _auth_note.set([""])


def reset_audit_auth_note(token: Token[list[str] | None]) -> None:
    _auth_note.reset(token)


def mark_request_auth_note(note: str) -> None:
    """Add `note` to each audit entry of the request being handled. Outside a request it does nothing."""
    holder = _auth_note.get()
    if holder is not None:
        holder[0] = note


TABLES = """
CREATE TABLE core_audit_log (
    id             BIGSERIAL PRIMARY KEY,
    actor_username TEXT NOT NULL DEFAULT '',
    action         TEXT NOT NULL,
    target_type    TEXT NOT NULL DEFAULT '',
    target_id      TEXT NOT NULL DEFAULT '',
    summary        TEXT NOT NULL DEFAULT '',
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX core_audit_created_idx ON core_audit_log (created_at DESC, id DESC);
CREATE INDEX core_audit_target_idx ON core_audit_log (target_type, id DESC);
"""


def record_audit(
    actor_username: str,
    action: str,
    target_type: str = "",
    target_id: str | int = "",
    summary: str = "",
    *,
    conn: Conn,
) -> None:
    """Record a change in the transaction that makes it, so that neither is saved without the other.

    A failure stops the change. For what changes nothing in this database, see ``record_event``.
    """
    conn.execute(
        "INSERT INTO core_audit_log (actor_username, action, target_type, target_id, summary) VALUES (%s, %s, %s, %s, %s)",
        _entry(actor_username, action, target_type, target_id, summary),
    )


def record_event(actor_username: str, action: str, target_type: str = "", target_id: str | int = "", summary: str = "") -> None:
    """Record something that has happened and cannot be undone here: a download, a message sent, or the count at the end
    of work saved in many steps. By then a failure must not tell the person that it did not happen, so it is logged.
    """
    try:
        with pool.connection() as conn:
            record_audit(actor_username, action, target_type, target_id, summary, conn=conn)
    except Exception:
        logger.exception("Could not record %s in the audit log", action)


def _entry(actor_username: str, action: str, target_type: str, target_id: str | int, summary: str) -> tuple[str, ...]:
    """The columns of an entry, cleaned."""
    action, target_type, summary = action.strip(), target_type.strip(), summary.strip()
    number = str(target_id).strip()
    # Some callers give the summary in place of the target.
    if not summary and not number and target_type and not _TARGET_TYPE_RE.match(target_type):
        summary = target_type
        derived = action.split(".", 1)[0].strip().lower()
        target_type = derived if _TARGET_TYPE_RE.match(derived) else ""
    note = (_auth_note.get() or [""])[0]
    if note and f"[{note}]" not in summary:
        summary = f"{summary} [{note}]".strip()
    return ((actor_username or "").strip(), action, OLD_TARGETS.get(target_type, target_type), number, summary)


def last_saved(conn: Conn, target_type: str, target_id: str | int, changed_at: datetime | None) -> str:
    """Who made the change of `changed_at`, and when, as a sentence. "" when the log does not say.

    An entry from before the change is about something else. Some tables do not keep that time: pass None.
    """
    entry = conn.execute(
        "SELECT actor_username, created_at FROM core_audit_log WHERE target_type = %s AND target_id = %s "
        "AND created_at >= COALESCE(%s::timestamptz - interval '5 seconds', '-infinity') ORDER BY id DESC LIMIT 1",
        (target_type, str(target_id), changed_at),
    ).fetchone()
    if not entry or not entry["actor_username"]:
        return ""
    return f"{entry['actor_username']} was the last to change this record, on {moment_in_words(entry['created_at'], city_timezone(conn))}."


def delete_old_entries(conn: Conn, years: int) -> int:
    """Delete entries older than the city's retention period. Returns how many."""
    return conn.execute(
        "DELETE FROM core_audit_log WHERE created_at < now() - make_interval(years => %s)", (years,)
    ).rowcount or 0


def find_entries(conn: Conn, text: str, limit: int, *, category: str = "", before_id: int = 0) -> list[Row]:
    """The newest entries with each of these words in what the page shows. `before_id` continues an earlier list."""
    return conn.execute(
        sql.SQL(
            "SELECT id, actor_username, action, target_type, target_id, summary, created_at FROM {} "
            "WHERE {} ILIKE ALL(%s) AND (%s = '' OR target_type = %s) AND (%s = 0 OR id < %s) ORDER BY id DESC LIMIT %s"
        ).format(ENTRIES, SHOWN_WORDS),
        (each_word(text), category, category, before_id, before_id, limit),
    ).fetchall()


def entry_categories(conn: Conn) -> list[str]:
    rows = conn.execute(
        sql.SQL("SELECT DISTINCT target_type FROM {} WHERE target_type <> '' ORDER BY target_type").format(ENTRIES)
    ).fetchall()
    return [r["target_type"] for r in rows]
