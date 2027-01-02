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


"""Agendas, to-dos and council submissions for people to read in a backup archive."""

import io
import json
import re

from ...answers.csv_utils import safe_csv_writer
from ...registry.module_parts import ReadableCopy

_SLUG_RE = re.compile(r"[^A-Za-z0-9._-]+")


def _csv_bytes(headers: list[str], rows: list[list]) -> bytes:
    buf = io.StringIO()
    writer = safe_csv_writer(buf)
    writer.writerow(headers)
    writer.writerows(rows)
    return buf.getvalue().encode("utf-8")


def _slug(text: str) -> str:
    return _SLUG_RE.sub("_", (text or "").strip()).strip("._") or "untitled"


_ITEM_FIELDS = (
    ("Section", "section"), ("Presenter", "presenter"), ("Revision Status", "revision_status"),
    ("Recommended Motion", "recommended_motion"), ("Fiscal Impact", "fiscal_impact"),
)


def _agenda_header_lines(agenda: dict) -> list[str]:
    lines = [
        f"# {agenda['title']}",
        "",
        f"- **Body:** {agenda['body'] or '—'}",
        f"- **Meeting Date:** {agenda['meeting_date'] or '—'}",
        f"- **Meeting Time:** {agenda['meeting_time'] or '—'}",
        f"- **Status:** {agenda['status'] or '—'}",
        f"- **Finalized At:** {agenda['finalized_at'] or '—'}",
    ]
    if agenda.get("minutes_attendance"):
        lines.append(f"- **Attendance:** {agenda['minutes_attendance']}")
    if agenda.get("minutes_notes"):
        lines.extend(["", "## Minutes Notes", "", agenda["minutes_notes"]])
    return lines


def _vote_words(motion: dict) -> str:
    return (
        f"Action={motion.get('minutes_action') or '—'}, "
        f"Motion={motion.get('minutes_motion_by') or '—'}, "
        f"Second={motion.get('minutes_second_by') or '—'}, "
        f"Vote={motion.get('minutes_vote') or '—'}"
    )


def _item_minutes_lines(it: dict) -> list[str]:
    further = [f"- **Further motion:** {motion['motion']}: {_vote_words(motion)}" for motion in it["motions"]]
    if not any(it.get(k) for k in ("minutes_action", "minutes_motion_by", "minutes_second_by", "minutes_vote", "minutes_notes")):
        return further
    notes = [f"  - Notes: {it['minutes_notes']}"] if it.get("minutes_notes") else []
    return [f"- **Minutes:** {_vote_words(it)}", *notes, *further]


def _item_lines(it: dict, docs: list[dict]) -> list[str]:
    lines = [f"### {it['position']}. {it['title']}"]
    lines.extend(f"- **{label}:** {it[key]}" for label, key in _ITEM_FIELDS if it.get(key))
    if it.get("description"):
        lines.extend(["", it["description"], ""])
    lines.extend(_item_minutes_lines(it))
    if docs:
        lines.append("- **Attachments:**")
        lines.extend(f"  - `{d['title']}` (`files/{d['object_key']}`, {d['filename']})" for d in docs)
    lines.append("")
    return lines


def _status_log_lines(logs: list[dict]) -> list[str]:
    if not logs:
        return []
    lines = ["## Status Log", ""]
    for lg in logs:
        note = f" — {lg['note']}" if lg.get("note") else ""
        lines.append(f"- `{lg['created_at']}` **{lg['actor_username'] or 'system'}**: {lg['action']}{note}")
    return lines


def _render_agenda_md(agenda: dict, items: list[dict], docs_by_item: dict[int, list[dict]], logs: list[dict]) -> str:
    lines = _agenda_header_lines(agenda)
    lines.extend(["", "## Agenda Items", ""])
    if not items:
        lines.append("_No items._")
    for it in items:
        lines.extend(_item_lines(it, docs_by_item.get(it["id"], [])))
    lines.extend(_status_log_lines(logs))
    return "\n".join(lines) + "\n"


def _write(tables: dict[str, list[dict]]) -> dict[str, str | bytes]:
    """A page for each agenda, spreadsheets of to-dos and council submissions, the settings and the templates."""
    files: dict[str, str | bytes] = {}
    items_by_agenda: dict[int, list[dict]] = {}
    backlog_items: list[dict] = []
    motions: dict[int, list[dict]] = {}
    for motion in sorted(tables["agenda_item_motions"], key=lambda m: (m["position"], m["id"])):
        motions.setdefault(motion["agenda_item_id"], []).append(motion)
    for it in ({**row, "motions": motions.get(row["id"], [])} for row in tables["agenda_items"]):
        if it["agenda_id"] is None:
            backlog_items.append(it)
        else:
            items_by_agenda.setdefault(it["agenda_id"], []).append(it)
    for lst in items_by_agenda.values():
        lst.sort(key=lambda x: (x["position"], x["id"]))

    docs_by_item: dict[int, list[dict]] = {}
    for d in tables["agenda_documents"]:
        docs_by_item.setdefault(d["agenda_item_id"], []).append(d)
    for lst in docs_by_item.values():
        lst.sort(key=lambda x: (x["position"], x["id"]))

    logs_by_agenda: dict[int, list[dict]] = {}
    for lg in tables["agenda_status_log"]:
        logs_by_agenda.setdefault(lg["agenda_id"], []).append(lg)

    for ag in tables["agendas"]:
        folder = f"{ag['meeting_date'] or 'undated'}_{ag['id']}_{_slug(ag['title'])}"
        md = _render_agenda_md(
            ag,
            items_by_agenda.get(ag["id"], []),
            docs_by_item,
            logs_by_agenda.get(ag["id"], []),
        )
        files[f"agendas/{folder}/agenda.md"] = md

    files["todos_and_backlog.csv"] = _csv_bytes(
        [
            "id", "title", "todo_status", "target_body", "target_date",
            "assigned_to", "recurrence", "recurrence_month", "section",
            "description", "created_at", "completed_at",
        ],
        [
            [
                it["id"], it["title"], it["todo_status"], it["target_body"],
                it["target_date"] or "", it["assigned_to"], it["recurrence"],
                it["recurrence_month"] or "", it["section"], it["description"],
                it["created_at"] or "", it["completed_at"] or "",
            ]
            for it in backlog_items
        ],
    )
    files["council_submissions.csv"] = _csv_bytes(
        [
            "id", "submitted_username", "title", "status", "target_agenda_id",
            "target_date", "target_note", "accepted_agenda_id",
            "reviewed_username", "review_note", "created_at", "reviewed_at",
        ],
        [
            [
                s["id"], s["submitted_username"], s["title"], s["status"],
                s["target_agenda_id"] or "", s["target_date"] or "",
                s["target_note"], s["accepted_agenda_id"] or "",
                s["reviewed_username"], s["review_note"],
                s["created_at"] or "", s["reviewed_at"] or "",
            ]
            for s in tables["council_submissions"]
        ],
    )
    files["agenda_preferences.json"] = json.dumps(tables["agenda_preferences"], indent=2)
    files["templates.json"] = json.dumps(tables["agenda_templates"], indent=2)
    return files


READABLE_COPY = ReadableCopy(
    tables=(
        "agendas", "agenda_items", "agenda_item_motions", "agenda_documents", "agenda_status_log", "council_submissions",
        "agenda_templates", "agenda_preferences",
    ),
    write=_write,
)
