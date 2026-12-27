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

"""Two people edit the same record: nobody's text is replaced without a yes.

A form sends, in one header, a short mark of what each field held when it was opened (`web/src/core/openedText.ts`).
Before a save, `ask_before_overwriting` compares the marks of the fields being saved with what is stored now. If somebody
changed one of them in between, the person is asked first and sees what the other text says. Without a yes nothing is
saved, and the form keeps what was typed.

Fields are compared, not the time of the last save. So a change to another field, a background job, or a second save by
the same person asks nothing, and neither does saving the same text that the other person did. A request without the
header, as a script or the assistant sends it, is not asked.

A form marks what the server sent it. Where that is not the column as it is stored, such as a list that gets the default
steps while it is empty, the caller gives `shown`: the same function that answers the form.

`update_row` and `upsert_row` call this by themselves. Other statements that save what people typed call it first.
"""

import json
import re
import zlib
from collections.abc import Callable
from decimal import Decimal
from os.path import commonprefix
from typing import Any
from urllib.parse import unquote

from psycopg import sql
from psycopg.types.json import Json, Jsonb

from .ask_first import ask_first, sent_header
from .audit import last_saved
from .rows import Conn, Row
from .words import counted

HEADER = "x-opened"

# How much of the other text the question shows, starting a little before the first difference.
_SHOWN = 240
_BEFORE = 40
_MAX_FIELDS = 3
_MARK_LENGTH = 8
# Never shown or compared, whatever a request says it had opened: secrets, and who did what to the record.
_NOT_TYPED = re.compile("password|secret|token|_key|(updated|created|reviewed)_by$")
# For `logged`, when the log does not keep these changes, or the person may not know which member of staff it was.
NOT_NAMED = ("", "")
_TAG = re.compile(r"<[^<>]*>")


def _steady_json(value: Any) -> str:
    """The value as `steadyJson` in `openedText.ts` writes it. A browser knows no 5.0, only 5."""
    if isinstance(value, dict):
        return f"{{{','.join(f'{json.dumps(key, ensure_ascii=False)}:{_steady_json(value[key])}' for key in sorted(value))}}}"
    if isinstance(value, list):
        return f"[{','.join(map(_steady_json, value))}]"
    if isinstance(value, float):
        return f"{Decimal(repr(value)):f}".removesuffix(".0")
    return json.dumps(value, ensure_ascii=False)


def mark(value: Any) -> str | None:
    """The mark of one value, as `openedText.ts` makes it. None for a number, date or yes/no: those are not text."""
    if isinstance(value, (list, dict)) and value:
        value = _steady_json(value)
    elif not value and not isinstance(value, (bool, int, float)):
        value = ""
    if not isinstance(value, str):
        return None
    text = value.replace("\r\n", "\n").strip(" \t\r\n")
    return f"{zlib.crc32(text.encode(errors='replace')):08x}"


def _as_stored(new: Any, stored: Any) -> Any:
    """A list on its way to the database, as it will be read back."""
    if isinstance(new, (Json, Jsonb)):
        return new.obj
    return json.loads(new) if isinstance(new, str) and new and isinstance(stored, (list, dict)) else new


def opened_marks() -> dict[str, str]:
    """What the fields held when the form was opened. Empty when the request does not say."""
    parts = [part.partition(":") for part in sent_header(HEADER).split(",")]
    marks = {unquote(name): mark for name, _, mark in parts if len(mark) == _MARK_LENGTH}
    return {name: mark for name, mark in marks.items() if not _NOT_TYPED.search(name)}


def changed_since_opened(stored: Row | dict) -> list[str]:
    """The fields that somebody else changed after this person opened the form."""
    now = {name: mark(stored[name]) for name in opened_marks().keys() & set(stored.keys())}
    return sorted(name for name, mark in now.items() if mark not in (None, opened_marks()[name]))


def _words(value: Any) -> str:
    return " ".join(_TAG.sub(" ", value).split()) if isinstance(value, str) else ""


def _their_text(name: str, stored: Any, new: Any) -> str:
    label = (name.partition(".")[2] or name).replace("_", " ").capitalize()  # "custom_data.roof" is the answer "roof"
    theirs, mine = _words(stored), _words(new)
    if not stored:
        return f"{label} is now empty."
    if not theirs or theirs == mine:
        return f"{label} was changed."
    start = max(0, len(commonprefix([theirs, mine])) - _BEFORE)
    end = start + _SHOWN
    return f"{label} now says: “{'…' if start else ''}{theirs[start:end]}{'…' if theirs[end:] else ''}”"


def _where(where: dict) -> tuple[sql.Composable, list]:
    parts = [sql.SQL("{} IS NOT DISTINCT FROM %s").format(sql.Identifier(column)) for column in where]
    return sql.SQL(" AND ").join(parts), list(where.values())


def _as_shown(stored: Row, shown: Callable[[Row], dict] | None) -> dict:
    """The stored texts as the form got them. Dates and numbers are not compared and stay as they are."""
    row = dict(stored)
    answered = shown(stored) if shown else {}
    return row | {name: answered[name] for name in answered.keys() & row.keys() if mark(row[name]) is not None}


def ask_before_overwriting(
    conn: Conn, table: str, changes: dict, where: dict, *, logged: tuple[str, str | int] | None = None,
    shown: Callable[[Row], dict] | None = None,
) -> None:
    """Ask before `changes` replaces what somebody else wrote in this row since the person opened it.

    Call it in the transaction that saves. The row stays locked, so nobody comes in between. `logged` is what the audit
    log calls the record, when that is not the table and the id; never the record that this row is a part of, whose
    entries can be about another part. `shown` makes of the stored row what the form got.
    """
    if not opened_marks().keys() & changes.keys():  # harmless: only spares the query for what would ask nothing
        return
    condition, params = _where(where)
    stored = conn.execute(
        sql.SQL("SELECT * FROM {} WHERE {} FOR UPDATE").format(sql.Identifier(table), condition), params
    ).fetchone()
    if stored is not None:
        ask_about(conn, _as_shown(stored, shown), changes, logged or (table, next(iter(where.values()))), row=" ".join(map(str, (table, *where.values()))))


def ask_about(conn: Conn, stored: dict, changes: dict, logged: tuple[str, str | int], *, row: str) -> None:
    """The same for `stored` texts that the caller has locked and read. `row` tells the questions of one save apart."""
    lost = {
        name: _as_stored(changes[name], stored[name])
        for name in changed_since_opened(stored)
        if name in changes and mark(_as_stored(changes[name], stored[name])) != mark(stored[name])
    }
    if not lost:
        return
    texts = [_their_text(name, stored[name], new) for name, new in lost.items()]
    more = [f"{counted(len(texts) - _MAX_FIELDS, 'more field')} changed."] if len(texts) > _MAX_FIELDS else []
    ask_first(
        f"overwrite {row}",
        "This was changed after you opened it. Replace the other text with yours?",
        because=[
            "" if logged == NOT_NAMED else last_saved(conn, *logged, stored.get("updated_at")),
            *texts[:_MAX_FIELDS],
            *more,
            "Cancel keeps what you typed here. To read all of the other text, open this page in a second tab.",
        ],
        button="Replace It",
        danger=True,
    )
