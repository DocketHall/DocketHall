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


"""What the assistant's tools for this module do. ``tools.py`` says who may use each."""
from __future__ import annotations


from ...refusals import NotFound, Refusal
from ...values.civic_time import clock_in_words
from ...values.dates import in_words, long_date, parse_date, parse_optional_date
from ...auth.roles import has_permission
from ...db import pool
from ...db.rows import Conn, Row
from ...registry.tool_call import ToolCall, ToolResult
from ...registry.tool_helpers import date_arg, extract_search_terms, sent_args, text_arg
from ...text.untrusted_text import wrap_untrusted
from ...text.words import in_sentence
from . import helpers, member_names, queries, text_search
from .backlog import add_to_backlog, assign_backlog_item_to_agenda, change_backlog_item
from .council_submissions import (
    CouncilSubmissionIn, CouncilSubmissionPatch, create_council_submission, update_council_submission,
)
from .item_documents import create_text_document, generate_document_from_template
from .item_filing import ArchiveToRecordsIn, archive_agenda_item_to_records
from .item_updates import change_item
from .items import delete_item
from .models import AgendaIn, BacklogItemIn, BacklogItemPatch, GenerateDocIn, ItemIn, ItemPatch, TextDocIn
from .publishing import finalize_agenda
from .starting import start_agenda
from .services import add_item_to_agenda, merge_items
from .submission_review import AcceptSubmissionIn, accept_submission, decline_submission
from .submission_rules import DeclineSubmissionIn


def _agenda(conn: Conn, agenda_id: int) -> Row:
    agenda = queries.agenda_details(conn, agenda_id)
    if not agenda:
        raise NotFound(f"Agenda #{agenda_id} not found")
    return agenda


def add_agenda_item_attachment_tool(args: dict, user: dict) -> ToolResult:
    """Attach a text document to an item, or to the one added last when none is named."""
    agenda_id = int(args["agenda_id"])
    with pool.connection() as conn:
        agenda = _agenda(conn, agenda_id)
        if args.get("item_id") is not None:
            item = queries.agenda_item(conn, agenda_id, int(args["item_id"]))
        else:
            item = queries.newest_item(conn, agenda_id)
    if not item:
        return {"ok": False, "error": f"No agenda item found on agenda #{agenda_id}. Add an agenda item first."}, None
    content = text_arg(args, "content")
    if not content:
        return {"ok": False, "error": "Attachment content cannot be empty"}, None
    title = text_arg(args, "title", "Attachment")
    create_text_document(agenda_id, item["id"], TextDocIn(title=title, content=content), user)
    return (
        {"ok": True, "agenda_id": agenda_id, "item_id": item["id"], "title": title},
        {"summary": f"Attached '{title}' to '{item['title']}' on {agenda['title']}", "route": f"/app/agendas/{agenda_id}"},
    )


def at_the_usual_time(args: dict, _planned: list[dict]) -> dict:
    """The arguments with the city's own meeting time when none was asked for, so that the person confirms it."""
    if text_arg(args, "meeting_time"):
        return args
    with pool.connection() as conn:
        return {**args, "meeting_time": helpers.load_preferences(conn)["meeting_time"]}


def create_agenda_tool(args: dict, user: dict) -> ToolResult:
    agenda = start_agenda(AgendaIn(
        title=text_arg(args, "title", "Meeting Agenda"), body=text_arg(args, "body", "City Council"),
        meeting_date=parse_date(text_arg(args, "meeting_date"), "meeting_date must be a valid YYYY-MM-DD date"),
        meeting_time=text_arg(args, "meeting_time") or None,
    ), user)
    agenda_id, when = agenda["id"], f"{in_words(agenda['meeting_date'])}, {clock_in_words(agenda['meeting_time'])}"
    shown = {k: agenda[k] for k in ("title", "body", "meeting_date", "status", "rental_warning")}
    shown["meeting_time"] = clock_in_words(agenda["meeting_time"])
    return (
        {"ok": True, "agenda_id": agenda_id, **shown},
        {"summary": f"Created agenda #{agenda_id}: {agenda['title']} ({agenda['body']}, {when})", "route": f"/app/agendas/{agenda_id}"},
    )


def add_agenda_item_tool(args: dict, user: dict) -> ToolResult:
    agenda_id = int(args["agenda_id"])
    section = text_arg(args, "section_name", "New Business")
    with pool.connection() as conn, conn.transaction():
        agenda = _agenda(conn, agenda_id)
        # Under the heading that is there, whatever its capitals.
        if there := queries.section_end(conn, agenda_id, section):
            section = there["section"]
        item = ItemIn(title=text_arg(args, "title"), section=section, description=text_arg(args, "description"))
        item_id = add_item_to_agenda(conn, agenda_id, item, user)
    return (
        {"ok": True, "item_id": item_id, "agenda_id": agenda_id, "title": item.title, "section_name": section},
        {"summary": f"Added item '{item.title}' to {agenda['title']}", "route": f"/app/agendas/{agenda_id}"},
    )


def update_agenda_item_tool(args: dict, user: dict) -> ToolResult:
    agenda_id, item_id = int(args["agenda_id"]), int(args["item_id"])
    changes = sent_args(args, "title", "description", "presenter", "recommended_motion", "fiscal_impact")
    if args.get("section_name") is not None:
        changes["section"] = text_arg(args, "section_name")
    if not changes:
        return {"ok": False, "error": "No fields provided to update"}, None
    with pool.connection() as conn, conn.transaction():
        agenda = _agenda(conn, agenda_id)
        if not queries.agenda_item(conn, agenda_id, item_id):
            return {"ok": False, "error": f"Agenda item #{item_id} not found on agenda #{agenda_id}"}, None
        change_item(conn, agenda_id, item_id, ItemPatch.model_validate(changes), user)
        title = queries.item_title(conn, item_id)
    return (
        {"ok": True, "item_id": item_id, "agenda_id": agenda_id, "title": title},
        {"summary": f"Updated item #{item_id} ('{title}') on {agenda['title']}", "route": f"/app/agendas/{agenda_id}"},
    )


def create_todo_tool(args: dict, user: dict) -> ToolResult:
    due = parse_optional_date(text_arg(args, "due_date"), "due_date must be a valid YYYY-MM-DD date")
    item = BacklogItemIn(
        title=text_arg(args, "title"), description=text_arg(args, "notes"), target_date=due, assigned_to=user["username"]
    )
    with pool.connection() as conn:
        todo_id = add_to_backlog(conn, item)
    return (
        {"ok": True, "todo_id": todo_id, "title": item.title, "due_date": due.isoformat() if due else None},
        {"summary": f"Added backlog todo: {item.title}", "route": "/app/backlog"},
    )


def list_agendas_tool(call: ToolCall) -> ToolResult:
    conn, args, user = call.conn, call.args, call.user
    lim = max(1, min(int(args.get("limit") or 8), 20))
    rows = queries.latest_agendas(conn, lim, published_only=not has_permission(user, "agendas.manage"))
    return (
        {
            "ok": True,
            "agendas": [
                {
                    "id": r["id"],
                    "title": r["title"],
                    "body": r["body"],
                    "meeting_date": r["meeting_date"].isoformat() if r["meeting_date"] else None,
                    "meeting_time": clock_in_words(r["meeting_time"]),
                    "status": r["status"],
                }
                for r in rows
            ],
        },
        None,
    )


def search_agendas_tool(call: ToolCall) -> ToolResult:
    conn, args, user = call.conn, call.args, call.user
    q = str(args.get("query") or "").strip()
    lim = max(1, min(int(args.get("limit") or 6), 15))
    if not q:
        return ({"ok": False, "error": "query is required"}, None)
    manages = has_permission(user, "agendas.manage")
    published_only = not manages
    terms = extract_search_terms(q) or [q]
    rows = text_search.search_agendas(conn, q, terms, lim, published_only=published_only)

    def _fallback_excerpt(full_text: str) -> str:
        if not full_text:
            return ""
        low = full_text.lower()
        for t in [q.lower(), *(t.lower() for t in terms)]:
            idx = low.find(t)
            if idx != -1:
                start = max(0, idx - 140)
                end = min(len(full_text), idx + len(t) + 220)
                return " ".join(full_text[start:end].split())
        return ""

    agendas_out = []
    places = text_search.places_found(conn, [r["id"] for r in rows], q, published_only=published_only)
    for r in rows:
        item_rows = text_search.matching_items(conn, r["id"], terms, 4, published_only=published_only)
        p_snip = " ".join((r["packet_snip"] or "").split()) or _fallback_excerpt(r["uploaded_packet_text"] or "")
        m_snip = " ".join((r["minutes_snip"] or "").split()) or _fallback_excerpt(r["uploaded_minutes_text"] or "")
        agendas_out.append({
            "id": r["id"],
            "title": r["title"],
            "body": r["body"],
            "meeting_date": r["meeting_date"].isoformat() if r["meeting_date"] else None,
            "status": r["status"],
            # Only the screens for managing agendas show what the files were called.
            "uploaded_packet_name": wrap_untrusted(r["uploaded_packet_name"]) if manages else "",
            "uploaded_minutes_name": wrap_untrusted(r["uploaded_minutes_name"]) if manages else "",
            "packet_excerpt": wrap_untrusted(p_snip[:600]) if p_snip else "",
            "minutes_excerpt": wrap_untrusted(m_snip[:600]) if m_snip else "",
            "found_in_files": [
                {
                    "where": wrap_untrusted(text_search.place_name(place)), "page": place["page"],
                    "excerpt": wrap_untrusted(" ".join(place["excerpt"].split())), "link": text_search.place_link(place),
                }
                for place in places.get(r["id"], [])[:5]
            ],
            "matched_items": [
                {"title": wrap_untrusted(ir["title"]), "section": wrap_untrusted(ir["section"]), "description": wrap_untrusted((ir["description"] or "")[:200])}
                for ir in item_rows
            ],
        })
    return ({"ok": True, "agendas": agendas_out}, None)


def get_agenda_details_tool(call: ToolCall) -> ToolResult:
    conn, args, user = call.conn, call.args, call.user
    ag_id = int(args["agenda_id"])
    ag = queries.agenda_details(conn, ag_id, published_only=not has_permission(user, "agendas.manage"))
    if not ag:
        return {"ok": False, "error": f"Agenda #{ag_id} not found"}, None
    rows = queries.agenda_items(conn, ag_id)
    # Before the text is marked, so that the sign-in names in it are still found.
    items = member_names.with_public_names(conn, [dict(zip(r.keys(), r, strict=True)) for r in rows])
    return (
        {
            "ok": True,
            "agenda": {
                "id": ag["id"],
                "title": ag["title"],
                "body": ag["body"],
                "meeting_date": ag["meeting_date"].isoformat() if ag["meeting_date"] else None,
                "meeting_time": clock_in_words(ag["meeting_time"]),
                "status": ag["status"],
                "finalized_at": ag["finalized_at"].isoformat() if ag["finalized_at"] else None,
                "minutes_status": ag["minutes_status"],
                "items": [
                    {"id": it["id"], "position": it["position"], "section": wrap_untrusted(it["section"]), "title": wrap_untrusted(it["title"]), "description": wrap_untrusted((it["description"] or "")[:300]), "presenter": wrap_untrusted(it["presenter"]), "recommended_motion": wrap_untrusted(it["recommended_motion"])}
                    for it in items
                ],
            },
        },
        None,
    )


def list_backlog_todos_tool(call: ToolCall) -> ToolResult:
    conn, args = call.conn, call.args
    q = str(args.get("query") or "").strip()
    st_f = str(args.get("status") or "").strip().lower()
    rows = queries.find_backlog_items(conn, q, st_f, 20)
    return (
        {
            "ok": True,
            "todos": [
                {
                    "id": r["id"],
                    "title": wrap_untrusted(r["title"]),
                    "description": wrap_untrusted((r["description"] or "")[:250]),
                    "target_body": r["target_body"],
                    "target_date": r["target_date"].isoformat() if r["target_date"] else None,
                    "status": r["todo_status"],
                    "assigned_to": r["assigned_to"],
                }
                for r in rows
            ],
        },
        None,
    )


def delete_agenda_item_tool(args: dict, user: dict) -> ToolResult:
    agenda_id, item_id = int(args["agenda_id"]), int(args["item_id"])
    with pool.connection() as conn:
        item = queries.agenda_item(conn, agenda_id, item_id)
    if not item:  # harmless: delete_item refuses it too, with less to say
        return {"ok": False, "error": f"Item #{item_id} not found on agenda #{agenda_id}"}, None
    delete_item(agenda_id, item_id, user)
    return (
        {"ok": True, "agenda_id": agenda_id, "deleted_item_id": item_id},
        {"summary": f"Deleted item '{item['title']}' from agenda #{agenda_id}", "route": f"/app/agendas/{agenda_id}"},
    )


def merge_agenda_items_tool(args: dict, user: dict) -> ToolResult:
    agenda_id, keep_id, remove_id = int(args["agenda_id"]), int(args["keep_item_id"]), int(args["remove_item_id"])
    changes = ItemPatch.model_validate(sent_args(args, "title", "description", "recommended_motion", "fiscal_impact"))
    with pool.connection() as conn, conn.transaction():
        gone = merge_items(conn, agenda_id, keep_id, remove_id, changes, user)
    return (
        {"ok": True, "agenda_id": agenda_id, "kept_item_id": keep_id, "removed_item_id": remove_id, "title": changes.title},
        {"summary": f"Merged '{gone}' into '{changes.title}' on agenda #{agenda_id}", "route": f"/app/agendas/{agenda_id}"},
    )


def _todo_changes(args: dict) -> BacklogItemPatch:
    changes = sent_args(args, "title", "assigned_to")
    if args.get("todo_status") is not None:
        changes["todo_status"] = text_arg(args, "todo_status").lower()
    if args.get("notes") is not None:
        changes["description"] = text_arg(args, "notes")
    if text_arg(args, "due_date"):
        changes["target_date"] = date_arg(args, "due_date")
    if not changes:
        raise Refusal("No fields provided to update")
    return BacklogItemPatch.model_validate(changes)


def update_todo_tool(args: dict, _user: dict) -> ToolResult:
    changes = _todo_changes(args)
    with pool.connection() as conn:
        row = change_backlog_item(conn, int(args["todo_id"]), changes)
    due, status = row["target_date"], row["todo_status"]
    # One that recurs is open again, for its next date.
    again = f", next due {long_date(due)}" if due and changes.todo_status == "done" != status else ""
    return (
        {"ok": True, "todo_id": row["id"], "title": row["title"], "todo_status": status, "due_date": due.isoformat() if due else None},
        {"summary": f"Updated todo '{row['title']}' ({in_sentence('todo_status', status)}{again})", "route": "/app/backlog"},
    )


def list_council_submissions_tool(call: ToolCall) -> ToolResult:
    conn, args, user = call.conn, call.args, call.user
    lim = max(1, min(int(args.get("limit") or 12), 25))
    st = str(args.get("status") or "").strip().lower()
    rows = queries.newest_submissions(conn, user["id"], st, lim, everyones=has_permission(user, "agendas.manage"))
    return (
        {"ok": True, "submissions": [{"id": r["id"], "title": wrap_untrusted(r["title"]), "section": wrap_untrusted(r["section"]), "submitted_by": r["submitted_username"], "status": r["status"], "target_date": r["target_date"].isoformat() if r["target_date"] else None, "description": wrap_untrusted((r["description"] or "")[:500])} for r in rows]},
        None,
    )


def propose_agenda_item_tool(args: dict, user: dict) -> ToolResult:
    title = text_arg(args, "title")
    with pool.connection() as conn:
        waiting = queries.pending_submission_titled(conn, user["id"], title)
    if waiting:
        return {
            "ok": False,
            "error": f"You already have a pending proposal titled '{title}' (submission_id={waiting['id']}). Use update_council_submission to change it.",
        }, None
    texts = {k: text_arg(args, k) for k in ("description", "recommended_motion", "fiscal_impact", "target_note")}
    proposal = create_council_submission(CouncilSubmissionIn.model_validate({
        "title": title, "section": text_arg(args, "section", "New Business"), **texts,
        "target_date": parse_optional_date(args.get("target_date"), "target_date must be a valid YYYY-MM-DD date"),
    }), user)
    return (
        {"ok": True, "submission_id": proposal["id"], "title": proposal["title"], "status": proposal["status"]},
        {"summary": f"Submitted agenda proposal '{proposal['title']}'", "route": "/app/council"},
    )


def update_council_submission_tool(args: dict, user: dict) -> ToolResult:
    changes: dict = sent_args(args, "title", "description", "section", "recommended_motion", "fiscal_impact", "target_note")
    if args.get("target_date") is not None:
        changes["target_date"] = parse_optional_date(text_arg(args, "target_date"), "target_date must be a valid YYYY-MM-DD date")
    if not changes:
        return {"ok": False, "error": "No fields provided to update"}, None
    proposal = update_council_submission(int(args["submission_id"]), CouncilSubmissionPatch(**changes), user)
    return (
        {"ok": True, "submission_id": proposal["id"], "title": proposal["title"], "status": proposal["status"]},
        {"summary": f"Updated agenda proposal '{proposal['title']}'", "route": "/app/council"},
    )


def archive_item_to_records_tool(args: dict, user: dict) -> ToolResult:
    agenda_id, is_public = int(args["agenda_id"]), bool(args.get("is_public"))
    # Private unless the person asked, though a screen that says nothing publishes what a finalized agenda has.
    body = ArchiveToRecordsIn(category=text_arg(args, "category"), is_public=is_public)
    record = archive_agenda_item_to_records(agenda_id, int(args["item_id"]), body, user)
    number, title = record["doc_number"], record["title"]
    return (
        {"ok": True, "doc_id": record["record_id"], "doc_number": number, "title": title, "is_public": is_public, "copied_files": record["copied_files"]},
        {"summary": f"Archived '{title}' to Records ({number})", "route": "/app/records-repo"},
    )


def finalize_agenda_tool(args: dict, user: dict) -> tuple[dict, dict | None]:
    with pool.connection() as conn, conn.transaction():
        agenda, newly_finalized = finalize_agenda(conn, int(args["agenda_id"]), user)
    verb = "Finalized agenda" if newly_finalized else "Already finalized: agenda"
    return (
        {"ok": True, "agenda_id": agenda["id"], "title": agenda["title"], "status": agenda["status"]},
        {"summary": f"{verb} #{agenda['id']}: {agenda['title']}", "route": f"/app/agendas/{agenda['id']}"},
    )


def assign_todo_to_agenda_tool(args: dict, user: dict) -> tuple[dict, dict | None]:
    agenda_id = int(args["agenda_id"])
    section = str(args.get("section_name") or "").strip() or "New Business"
    item_id = assign_backlog_item_to_agenda(int(args["todo_id"]), agenda_id, user, section=section)
    with pool.connection() as conn:
        title = queries.item_title(conn, item_id)
    return (
        {"ok": True, "item_id": item_id, "agenda_id": agenda_id, "title": title},
        {"summary": f"Assigned '{title}' to agenda #{agenda_id}", "route": f"/app/agendas/{agenda_id}"},
    )


def decide_council_submission_tool(args: dict, user: dict) -> tuple[dict, dict | None]:
    decision = str(args["decision"]).strip().lower()
    if decision not in ("accept", "decline"):
        return {"ok": False, "error": "Invalid decision. Must be 'accept' or 'decline'."}, None
    sub_id = int(args["submission_id"])
    if decision == "decline":
        res = decline_submission(
            sub_id, DeclineSubmissionIn(review_note=str(args.get("review_note") or "")), user
        )
        return (
            {"ok": True, "submission_id": sub_id, **res},
            {"summary": f"Declined submission #{sub_id}", "route": "/app/council"},
        )
    if args.get("agenda_id") is None:
        return {"ok": False, "error": "agenda_id is required to accept a submission"}, None
    res = accept_submission(sub_id, AcceptSubmissionIn(agenda_id=int(args["agenda_id"])), user)
    return (
        {"ok": True, "submission_id": sub_id, **res},
        {
            "summary": f"Accepted submission #{sub_id} onto agenda #{res['agenda_id']}",
            "route": f"/app/agendas/{res['agenda_id']}",
        },
    )


def list_document_templates_tool(call: ToolCall) -> ToolResult:
    doc_kind = text_arg(call.args, "doc_kind")
    rows = queries.document_templates(call.conn, doc_kind=doc_kind)
    return (
        {
            "ok": True,
            "templates": [
                {
                    "id": r["id"],
                    "name": r["name"] if r["is_system"] else wrap_untrusted(r["name"]),
                    "doc_kind": r["doc_kind"],
                    "description": (r["description"] or "") if r["is_system"] else wrap_untrusted(r["description"] or ""),
                    "is_system": bool(r["is_system"]),
                }
                for r in rows
            ],
        },
        None,
    )


def get_document_template_tool(call: ToolCall) -> ToolResult:
    raw_id = call.args.get("template_id")
    name = text_arg(call.args, "name")
    if raw_id is None and not name:
        return {"ok": False, "error": "Provide template_id or name."}, None
    template_id = int(raw_id) if raw_id is not None else None
    row = queries.document_template(call.conn, template_id=template_id, name=name)
    if not row:
        return {"ok": False, "error": "Document template not found."}, None
    body_text = row["body_template"] or ""
    if not row["is_system"]:
        body_text = wrap_untrusted(body_text)
    return (
        {
            "ok": True,
            "template": {
                "id": row["id"],
                "name": row["name"] if row["is_system"] else wrap_untrusted(row["name"]),
                "doc_kind": row["doc_kind"],
                "description": (row["description"] or "") if row["is_system"] else wrap_untrusted(row["description"] or ""),
                "is_system": bool(row["is_system"]),
                "body_template": body_text,
            },
        },
        None,
    )


def generate_document_from_template_tool(args: dict, user: dict) -> ToolResult:
    agenda_id = int(args["agenda_id"])
    item_id = int(args["item_id"])
    title = text_arg(args, "title")
    doc_kind = text_arg(args, "doc_kind", "resolution").lower()
    doc_number = text_arg(args, "doc_number")
    body = GenerateDocIn.model_validate({
        "doc_kind": doc_kind,
        "doc_number": doc_number,
        "title": title,
        "body": text_arg(args, "body"),
        "effective_date": text_arg(args, "effective_date"),
        "signatory_primary": text_arg(args, "signatory_primary", "Mayor"),
        "signatory_secondary": text_arg(args, "signatory_secondary", "City Clerk"),
    })
    generate_document_from_template(agenda_id, item_id, body, user)
    label = f"{doc_number} — {title}" if doc_number else title
    return (
        {"ok": True, "agenda_id": agenda_id, "item_id": item_id, "doc_kind": doc_kind, "title": label},
        {"summary": f"Generated {doc_kind} PDF '{label}' on agenda #{agenda_id}", "route": f"/app/agendas/{agenda_id}"},
    )
