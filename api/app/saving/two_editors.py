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

Texts, amounts and dates are compared. Yes/no, places in a list and the numbers of other records are not: these are
picked, not typed. Both sides write a number, a date or a moment the same way before they make its mark.

A list is compared line by line where each line has a name, such as the items of a checklist (`_kept_lines`). Two people
who change different lines are not asked, and both changes stay. So whoever saves a list saves what this gives back.

Fields are compared, not the time of the last save. So a change to another field, a background job, or a second save by
the same person asks nothing, and neither does saving the same text that the other person did. A request without the
header, as a script or the assistant sends it, is not asked.

A form marks what the server sent it. Where that is not the column as it is stored, such as a list that gets the default
steps while it is empty, the caller gives `shown`: the same function that answers the form.

`update_row` and `upsert_row` call this by themselves. Other statements that save what people typed call it first, and
save the lists that it returns.
"""

import json
import re
import zlib
from collections.abc import Callable
from datetime import date, datetime
from decimal import Decimal
from os.path import commonprefix
from typing import Any
from urllib.parse import unquote
from zoneinfo import ZoneInfo

from psycopg import sql
from psycopg.types.json import Json, Jsonb

from .ask_first import ask_first, sent_header
from ..audit import last_saved
from ..values.civic_time import city_timezone, clock_in_words
from ..values.dates import box_text, in_words, moment_in_words, saved_moment
from ..values.money import format_cents, money_text, read_signed_cents
from ..db.rows import Conn, Row
from ..text.words import counted

HEADER = "x-opened"

# How much of the other text the question shows, starting a little before the first difference.
_SHOWN = 240
_BEFORE = 40
_MAX_FIELDS = 3
_MARK_LENGTH = 8
# Never shown or compared, whatever a request says it had opened: secrets, who did what to the record and when, places
# in a list, and the numbers of other records, which people pick from a menu.
_NOT_TYPED = re.compile("password|secret|token|_key|(updated|created|reviewed)_(by|at)$|(?<!parcel)_id$|^(sort_order|position|queue_order|pos_row|pos_col)$")
# What a line of a list is known by: the first of these that it has. The same names as in `openedText.ts`.
_NAMED_BY = ("key", "item", "member", "step_name", "label", "name")
# Lists whose lines only make sense together: a tally counts the votes, a bill is the sum of its lines, and each tier
# begins where the one before it ends. These are compared as one, and the question names the lines.
TOGETHER = frozenset({"minutes_roll_call", "line_items", "water_tiers", "valuation_brackets"})
# For `logged`, when the log does not keep these changes, or the person may not know which member of staff it was.
NOT_NAMED = ("", "")
_TAG = re.compile(r"<[^<>]*>")
_DAY = re.compile(r"\d{4}-\d\d-\d\d")


def _steady_json(value: Any) -> str:
    """The value as `steadyJson` in `openedText.ts` writes it. A browser knows no 5.0, only 5."""
    if isinstance(value, dict):
        return f"{{{','.join(f'{json.dumps(key, ensure_ascii=False)}:{_steady_json(value[key])}' for key in sorted(value))}}}"
    if isinstance(value, list):
        return f"[{','.join(map(_steady_json, value))}]"
    if isinstance(value, float):
        return f"{Decimal(repr(value)):f}".removesuffix(".0")
    return json.dumps(value, ensure_ascii=False)


def _crc(text: str) -> str:
    return f"{zlib.crc32(text.encode(errors='replace')):08x}"


def _digits(value: float | Decimal) -> str:
    """A number as a browser writes it: 5, not 5.00."""
    text = f"{Decimal(repr(value)) if isinstance(value, float) else Decimal(value):f}"
    return (text.rstrip("0").rstrip(".") if "." in text else text) if value else "0"


def _as_text(value: Any) -> Any:
    """A number, a date or a moment as text, the same as `asText` in `openedText.ts`. Moments are compared to the minute."""
    if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
        return _digits(value)
    if moment := saved_moment(value):
        return f"{box_text(moment)}Z"
    return value.isoformat() if isinstance(value, date) else value


def mark(value: Any) -> str | None:
    """The mark of one value, as `openedText.ts` makes it. None for yes/no: nobody types that."""
    if isinstance(value, bool):
        return None
    text = _as_text(value)
    if isinstance(text, (list, dict)) and text:
        text = _steady_json(text)
    text = text or ""
    return _crc(text.replace("\r\n", "\n").strip(" \t\r\n")) if isinstance(text, str) else None


def _as_stored(new: Any, stored: Any, zone: ZoneInfo) -> Any:
    """What is on its way to the database, as the form will get it: a list, an amount, or a moment by the clocks in the city."""
    if isinstance(new, str) and isinstance(stored, str) and stored.startswith("$"):
        return money_text(new)
    if isinstance(new, str) and "$" in new and isinstance(stored, float):  # a form that shows amounts as numbers of dollars
        return (read_signed_cents(new) or 0) / 100
    if isinstance(new, datetime) and new.tzinfo and isinstance(stored, str) and not saved_moment(stored):
        return box_text(new, zone)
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


def _line_name(line: Any) -> str:
    """What this line of a list is known by, or ""."""
    if isinstance(line, dict):
        return next((line[name] for name in _NAMED_BY if line.get(name) and isinstance(line[name], str)), "")
    return line if isinstance(line, str) else ""


def _lines(value: list | None) -> dict[str, Any] | None:
    """The lines of a list by name. None when a line has no name or two have the same."""
    lines = {_line_name(line): line for line in value or []}
    return lines if len(lines) == len(value or []) and "" not in lines else None


def _opened_lines(name: str) -> dict[str, str] | None:
    """The marks of the lines that this list had when the form was opened, by the mark of their name and in their order."""
    first = f"{name}#"
    lines = {part.removeprefix(first): made for part, made in opened_marks().items() if part.startswith(first)}
    return lines if lines or opened_marks()[name] == mark(None) else None


def _in_order(kept: dict[str, Any], opened: list[str], theirs: list[str], mine: list[str]) -> list:
    """The lines as the other person ordered them, unless this person moved one. A line only one of them has stays after its neighbour."""
    both = [_crc(line) for line in mine if _crc(line) in opened]
    moved = both != [line for line in opened if line in both]
    first, second = (mine, theirs) if moved else (theirs, mine)
    order = [line for line in first if line in kept]
    for at, line in enumerate(second):
        if line in kept and line not in order:
            before = [other for other in second[:at] if other in order]
            order.insert(order.index(before[-1]) + 1 if before else 0, line)
    return [kept[line] for line in order]


def _kept_lines(name: str, stored: list | None, new: list) -> tuple[list, dict[str, tuple[Any, Any]]] | None:
    """What to save when two people changed one list, and the lines that both changed, as (theirs, mine).

    None for a list that can only be compared as one.
    """
    opened, theirs, mine = _opened_lines(name), _lines(stored), _lines(new)
    if name.rpartition(".")[2] in TOGETHER or opened is None or theirs is None or mine is None:
        return None
    kept, both = {}, {}
    for line in theirs | mine:
        before = opened.get(_crc(line))
        now, sent = (mark(lines[line]) if line in lines else None for lines in (theirs, mine))
        source = theirs if sent == before else mine
        if source is mine and now not in (before, sent):
            both[line] = (theirs.get(line), mine.get(line))
        if line in source:
            kept[line] = source[line]
    return _in_order(kept, list(opened), list(theirs), list(mine)), both


def _like(sent: Any, value: list) -> Any:
    """The list, wrapped for the database as the one that was sent."""
    if isinstance(sent, (Json, Jsonb)):
        return type(sent)(value)
    return json.dumps(value) if isinstance(sent, str) else value


def _words(name: str, value: Any, zone: ZoneInfo) -> str:
    """The value as people read it. "" when it cannot be said in a few words."""
    if isinstance(value, dict):
        said = (_words("", part, zone) for part in value.values() if isinstance(part, str) and part != _line_name(value))
        return ", ".join(part for part in said if part)
    if moment := saved_moment(value):
        return moment_in_words(moment, zone)
    text = value.isoformat() if isinstance(value, date) else value
    if isinstance(text, str) and name.endswith("_time"):
        return clock_in_words(text)
    if isinstance(text, str):
        return in_words(text) if _DAY.match(text) else " ".join(_TAG.sub(" ", text).split())
    if isinstance(text, (int, float, Decimal)) and not isinstance(text, bool):
        return format_cents(int(text)) if name.endswith("_cents") else _digits(text)
    return ""


def _their_text(name: str, stored: Any, new: Any, zone: ZoneInfo, label: str = "") -> str:
    # "custom_data.roof" is the answer "roof".
    label = label or (name.partition(".")[2] or name).removesuffix("_cents").replace("_", " ").capitalize()
    theirs, mine = _words(name, stored, zone), _words(name, new, zone)
    if stored in (None, "", [], {}):
        return f"{label} is now empty."
    if not theirs or theirs == mine:
        return f"{label} was changed."
    start = max(0, len(commonprefix([theirs, mine])) - _BEFORE)
    end = start + _SHOWN
    return f"{label} now says: “{'…' if start else ''}{theirs[start:end]}{'…' if theirs[end:] else ''}”"


def _line_text(line: str, theirs: Any, mine: Any, zone: ZoneInfo) -> str:
    label = str((theirs or mine).get("label") or line) if isinstance(theirs or mine, dict) else line
    return f"{label} was removed." if theirs is None else _their_text("", theirs, mine, zone, label)


def _their_lines(name: str, stored: Any, new: Any, zone: ZoneInfo) -> list[str]:
    """For a list that is saved as one: each line that the other person changed. Without names, the list itself."""
    theirs = _lines(stored) if isinstance(stored, list) else None
    opened = _opened_lines(name) if isinstance(new, list) else None
    if theirs is None or opened is None:
        return [_their_text(name, stored, new, zone)]
    changed = [_line_text(line, value, None, zone) for line, value in theirs.items() if opened.get(_crc(line)) != mark(value)]
    return changed or [_their_text(name, stored, new, zone)]


def _with_amounts(row: Row | dict) -> dict:
    """An amount is stored as `fee_cents`, and forms get and send it as `fee`."""
    values = dict(row)
    return {name.removesuffix("_cents"): format_cents(cents) for name, cents in values.items() if name.endswith("_cents")} | values


def _where(where: dict) -> tuple[sql.Composable, list]:
    parts = [sql.SQL("{} IS NOT DISTINCT FROM %s").format(sql.Identifier(column)) for column in where]
    return sql.SQL(" AND ").join(parts), list(where.values())


def _as_shown(stored: Row, shown: Callable[[Row], dict] | None) -> dict:
    """The stored values as the form got them. The time of the last change stays as it is, to find who made it."""
    return _with_amounts(stored) | {name: value for name, value in (shown(stored) if shown else {}).items() if name != "updated_at"}


def ask_before_overwriting(
    conn: Conn, table: str, changes: dict, where: dict, *, logged: tuple[str, str | int] | None = None,
    shown: Callable[[Row], dict] | None = None,
) -> dict:
    """Ask before `changes` replaces what somebody else wrote in this row since the person opened it.

    Returns what to save: the changes, with the lines of a list that only the other person changed.

    Call it in the transaction that saves. The row stays locked, so nobody comes in between. `logged` is what the audit
    log calls the record, when that is not the table and the id; never the record that this row is a part of, whose
    entries can be about another part. `shown` makes of the stored row what the form got.
    """
    if not opened_marks().keys() & _with_amounts(changes).keys():  # harmless: only spares the query for what would ask nothing
        return changes
    condition, params = _where(where)
    stored = conn.execute(
        sql.SQL("SELECT * FROM {} WHERE {} FOR UPDATE").format(sql.Identifier(table), condition), params
    ).fetchone()
    if stored is None:
        return changes
    return ask_about(conn, _as_shown(stored, shown), changes, logged or (table, next(iter(where.values()))), row=" ".join(map(str, (table, *where.values()))))


def ask_about(conn: Conn, stored: dict, changes: dict, logged: tuple[str, str | int], *, row: str) -> dict:
    """The same for `stored` values that the caller has locked and read. `row` tells the questions of one save apart."""
    save, sent, zone, texts = dict(changes), _with_amounts(changes), city_timezone(conn), []
    for name in changed_since_opened(stored):
        if name not in sent or isinstance(sent[name], sql.Composable):
            continue
        new = _as_stored(sent[name], stored[name], zone)
        if mark(new) == mark(stored[name]):
            continue
        merged = _kept_lines(name, stored[name], new) if isinstance(new, list) else None
        if merged is None:
            texts += _their_lines(name, stored[name], new, zone)
        else:
            save[name] = _like(sent[name], merged[0])
            texts += [_line_text(line, theirs, mine, zone) for line, (theirs, mine) in merged[1].items()]
    if texts:
        _ask(list(dict.fromkeys(texts)), "" if logged == NOT_NAMED else last_saved(conn, *logged, stored.get("updated_at")), row)
    return save


def _ask(texts: list[str], who: str, row: str) -> None:
    more = [f"{counted(len(texts) - _MAX_FIELDS, 'more field')} changed."] if len(texts) > _MAX_FIELDS else []
    ask_first(
        f"overwrite {row}",
        "This was changed after you opened it. Replace the other text with yours?",
        because=[
            who,
            *texts[:_MAX_FIELDS],
            *more,
            "Cancel keeps what you typed here. To read all of the other text, open this page in a second tab.",
        ],
        button="Replace It",
        danger=True,
    )
