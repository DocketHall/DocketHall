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

"""Staff agenda management and supporting document object storage."""
"""Core agenda, council submission, item, document, and live meeting routes."""
import json
import logging

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from ..audit import record_audit
from ..auth.config import is_demo_mode, require_not_demo_mode
from ..db import pool
from ..mail import send_notification_email
from ..registry import is_module_enabled, require_public_card_enabled
from ..subscriptions import notify_topic_subscribers
from .helpers import (
    _COUNCIL_FINALIZED_WHERE,
    load_agenda,
    load_preferences,
    log_agenda_event,
    media_row,
    media_text_problem,
    require_image_descriptions,
    require_media_accessibility,
    validate_media,
    get_agenda_viewer_user,
    get_staff_user,
)
from .models import (
    AgendaIn,
    AgendaPatch,
    SaveTemplateIn,
)
from .schema import (
    remove_storage_objects,
)
from datetime import UTC, datetime
from .packets import prewarm_finalized_agenda_pdfs_async
from .. import webhooks
from ..paging import PAGE_SIZE, Limit, Offset, cut_page

router = APIRouter()
logger = logging.getLogger(__name__)

@router.get("")
def list_agendas(response: Response, status: str | None = None, _: dict = Depends(get_staff_user), limit: Limit = PAGE_SIZE, offset: Offset = 0):
    sql = (
        "SELECT a.id, a.title, a.body, a.meeting_date, a.meeting_time, a.status, a.finalized_at, "
        "       a.created_at, a.updated_at, a.media_url, a.media_type, a.minutes_status, a.amended_at, "
        "       COUNT(DISTINCT i.id) AS item_count, "
        "       COUNT(d.id) AS doc_count "
        "FROM agendas a "
        "LEFT JOIN agenda_items i ON i.agenda_id = a.id "
        "LEFT JOIN agenda_documents d ON d.agenda_item_id = i.id "
    )
    params: list = []
    if status:
        sql += "WHERE a.status = %s "
        params.append(status)
    sql += "GROUP BY a.id ORDER BY a.updated_at DESC, a.id DESC LIMIT %s OFFSET %s"
    params.extend([limit + 1, offset])

    with pool.connection() as conn:
        rows = conn.execute(sql, params).fetchall()
    rows = cut_page(response, rows, limit, offset)
    return [
        {
            "id": r[0],
            "title": r[1],
            "body": r[2],
            "meeting_date": r[3].isoformat() if r[3] else None,
            "meeting_time": r[4],
            "status": r[5],
            "finalized_at": r[6].isoformat() if r[6] else None,
            "created_at": r[7].isoformat() if r[7] else None,
            "updated_at": r[8].isoformat() if r[8] else None,
            "media_url": r[9],
            "media_type": r[10],
            "minutes_status": r[11],
            "amended_at": r[12].isoformat() if r[12] else None,
            "item_count": r[13],
            "doc_count": r[14],
        }
        for r in rows
    ]


@router.post("", status_code=201)
def create_agenda(body: AgendaIn, user: dict = Depends(get_staff_user)):
    title = body.title.strip()
    governing_body = body.body.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Agenda title is required")
    if not governing_body:
        raise HTTPException(status_code=400, detail="Governing body is required")
    with pool.connection() as conn:
        prefs = load_preferences(conn)
        if governing_body not in prefs["bodies"]:
            raise HTTPException(
                status_code=400, detail="Body must be one of the configured agenda bodies"
            )
        mtime = (
            body.meeting_time.strip()
            if body.meeting_time is not None
            else prefs["meeting_time"]
        )
        default_status = prefs["categories"][0]["name"] if prefs.get("categories") else "In-Progress Agendas"
        row = conn.execute(
            "INSERT INTO agendas (title, body, meeting_date, meeting_time, status, created_by) "
            "VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
            (title, governing_body, body.meeting_date, mtime, default_status, user["id"]),
        ).fetchone()
        agenda_id = row[0]

        note = ""
        if body.template_id is not None:
            trow = conn.execute(
                "SELECT name, items FROM agenda_templates WHERE id = %s",
                (body.template_id,),
            ).fetchone()
            if not trow:
                raise HTTPException(status_code=404, detail="Template not found")
            note = f"From template: {trow[0]}"
            for idx, it in enumerate(trow[1] or [], start=1):
                conn.execute(
                    "INSERT INTO agenda_items "
                    "(agenda_id, position, title, description, section, presenter, recommended_motion, fiscal_impact) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                    (
                        agenda_id,
                        idx,
                        str(it.get("title", "")).strip() or f"Item {idx}",
                        str(it.get("description", "")).strip(),
                        str(it.get("section", "")).strip(),
                        str(it.get("presenter", "")).strip(),
                        str(it.get("recommended_motion", "")).strip(),
                        str(it.get("fiscal_impact", "")).strip(),
                    ),
                )
        log_agenda_event(conn, agenda_id, "created", user["username"], note)
        loaded = load_agenda(conn, agenda_id)
    record_audit(user["username"], "agenda.created", "agendas", str(agenda_id), f"Created agenda '{title}'")
    return loaded




def _query_finalized_agendas(response: Response, limit: int, offset: int) -> list[dict]:
    sql = (
        "SELECT a.id, a.title, a.body, a.meeting_date, a.meeting_time, a.status, "
        "       a.finalized_at, a.created_at, a.updated_at, a.media_url, a.media_type, a.minutes_status, a.amended_at, "
        "       COUNT(DISTINCT i.id) AS item_count, "
        "       COUNT(d.id) AS doc_count, "
        "       a.media_captions_confirmed AND a.media_transcript <> '', "
        "       a.media_captions_confirmed AND a.media_captions_vtt <> '' "
        "FROM agendas a "
        "LEFT JOIN agenda_items i ON i.agenda_id = a.id "
        "LEFT JOIN agenda_documents d ON d.agenda_item_id = i.id "
        f"WHERE {_COUNCIL_FINALIZED_WHERE} "
        "GROUP BY a.id ORDER BY a.meeting_date DESC NULLS LAST, a.updated_at DESC, a.id DESC LIMIT %s OFFSET %s"
    )
    with pool.connection() as conn:
        rows = conn.execute(sql, (limit + 1, offset)).fetchall()
    rows = cut_page(response, rows, limit, offset)
    return [
        {
            "id": r[0],
            "title": r[1],
            "body": r[2],
            "meeting_date": r[3].isoformat() if r[3] else None,
            "meeting_time": r[4],
            "status": r[5],
            "finalized_at": r[6].isoformat() if r[6] else None,
            "created_at": r[7].isoformat() if r[7] else None,
            "updated_at": r[8].isoformat() if r[8] else None,
            "media_url": r[9],
            "media_type": r[10],
            "minutes_status": r[11],
            "amended_at": r[12].isoformat() if r[12] else None,
            "item_count": r[13],
            "doc_count": r[14],
            "has_transcript": bool(r[15]),
            "has_captions": bool(r[16]),
        }
        for r in rows
    ]


@router.get("/public", dependencies=[Depends(require_public_card_enabled("agendas"))])
def list_public_finalized_agendas(response: Response, limit: Limit = PAGE_SIZE, offset: Offset = 0):
    """Publicly list finalized meeting agendas and minutes."""
    return {"items": _query_finalized_agendas(response, limit, offset)}


@router.get("/council")
def list_council_finalized_agendas(
    response: Response,
    limit: Limit = PAGE_SIZE,
    offset: Offset = 0,
    _: dict = Depends(get_agenda_viewer_user),
):
    """List finalized council agendas (agenda-only access for council members)."""
    return _query_finalized_agendas(response, limit, offset)


@router.get("/council-members")
def list_council_roster(_: dict = Depends(get_staff_user)):
    """Return councilmember names from user accounts and historical roll-call votes."""
    names: list[str] = []
    seen: set[str] = set()
    with pool.connection() as conn:
        u_rows = conn.execute(
            "SELECT username FROM users WHERE is_active = TRUE AND role = 'council_member' ORDER BY username"
        ).fetchall()
        for r in u_rows:
            n = (r[0] or "").strip()
            if n and n.lower() not in seen:
                seen.add(n.lower())
                names.append(n)
        rc_rows = conn.execute(
            "SELECT minutes_roll_call FROM agenda_items WHERE jsonb_array_length(minutes_roll_call) > 0 ORDER BY id DESC LIMIT 50"
        ).fetchall()
        for r in rc_rows:
            if isinstance(r[0], list):
                for entry in r[0]:
                    n = str(entry.get("member") or "").strip()
                    if n and n.lower() not in seen:
                        seen.add(n.lower())
                        names.append(n)
    return {"members": names}


@router.get("/ordinance-history")
def list_ordinance_passage_history(_: dict = Depends(get_staff_user)):
    """Return passage history for ordinances and resolutions tracked across meeting agendas."""
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT i.id, i.ordinance_number, i.title, i.minutes_action, i.minutes_motion_by, "
            "       i.minutes_second_by, i.minutes_vote, i.minutes_roll_call, "
            "       a.id, a.title, a.body, a.meeting_date "
            "FROM agenda_items i "
            "JOIN agendas a ON a.id = i.agenda_id "
            "WHERE i.ordinance_number <> '' OR i.title ILIKE '%ordinance%' OR i.title ILIKE '%resolution%' "
            "ORDER BY a.meeting_date DESC NULLS LAST, i.id DESC "
            "LIMIT 100"
        ).fetchall()
    return {
        "items": [
            {
                "item_id": r[0],
                "ordinance_number": r[1] or "",
                "title": r[2],
                "minutes_action": r[3] or "",
                "minutes_motion_by": r[4] or "",
                "minutes_second_by": r[5] or "",
                "minutes_vote": r[6] or "",
                "minutes_roll_call": r[7] if isinstance(r[7], list) else [],
                "agenda_id": r[8],
                "agenda_title": r[9],
                "body": r[10] or "",
                "meeting_date": r[11].isoformat() if r[11] else "",
            }
            for r in rows
        ]
    }


@router.get("/{agenda_id}")
def get_agenda(agenda_id: int, _: dict = Depends(get_staff_user)):
    with pool.connection() as conn:
        agenda = load_agenda(conn, agenda_id)
    if not agenda:
        raise HTTPException(status_code=404, detail="Agenda not found")
    return agenda


def finalize_agenda(
    conn, agenda_id: int, user: dict, *, status: str | None = None, require_descriptions: bool = True
) -> tuple[dict, bool]:
    """Finalize an agenda in the caller's transaction. Returns (agenda, newly_finalized).

    When newly_finalized is True, call notify_agenda_finalized() after the transaction commits.
    `status` defaults to the city's finalized category.
    """
    prev = conn.execute(
        "SELECT status, finalized_at FROM agendas WHERE id = %s FOR UPDATE", (agenda_id,)
    ).fetchone()
    if not prev:
        raise HTTPException(status_code=404, detail="Agenda not found")
    categories = load_preferences(conn)["categories"]
    final_names = [
        c["name"] for c in categories if c["warn_on_leave"] or c["name"].lower().startswith("finalized")
    ]
    prev_status = prev[0] or ""
    if prev[1] is not None or prev_status.lower().startswith("finalized"):
        return load_agenda(conn, agenda_id), False
    if require_descriptions:
        require_image_descriptions(conn, agenda_id)
        require_media_accessibility(conn, agenda_id)
    next_status = status or (final_names[0] if final_names else "Finalized Agendas")
    conn.execute(
        "UPDATE agendas SET status = %s, finalized_at = now(), scheduled_publish_at = NULL, updated_at = now() "
        "WHERE id = %s",
        (next_status, agenda_id),
    )
    log_agenda_event(conn, agenda_id, f"moved to {next_status}", user["username"])
    loaded = load_agenda(conn, agenda_id)
    record_audit(
        user["username"], "agenda.finalized", "agendas", agenda_id, f"Finalized agenda '{loaded['title']}'", conn=conn
    )
    return loaded, True


def prewarm_agenda_pdfs(agenda_id: int) -> None:
    """Render the packet and minutes ahead of the first reader. Call after commit."""

    prewarm_finalized_agenda_pdfs_async(agenda_id)


def notify_agenda_finalized(agenda: dict, user: dict, request: Request | None = None, *, conn=None) -> None:
    """Queue mail and webhooks about a newly finalized agenda. Call inside the transaction that finalized it."""
    agenda_id = agenda["id"]
    send_notification_email(
        "agendas_finalized",
        f"[DocketHall] Agenda Finalized: {agenda['title']}",
        f"Agenda '{agenda['title']}' ({agenda['body']}, {agenda['meeting_date']}) was finalized by {user['username']}.",
        link_path=f"/app#agendas/{agenda_id}",
        request=request,
        conn=conn,
    )
    notify_topic_subscribers(
        "agendas",
        f"[DocketHall] New Meeting Agenda Published: {agenda['title']}",
        f"A finalized agenda for {agenda['body']} ({agenda['title']}, {agenda['meeting_date']}) has been published.",
        link_path="/#agendas",
        request=request,
        conn=conn,
    )
    webhooks.dispatch_webhook_event("agenda.finalized", {"agenda_id": agenda_id, "status": "finalized"}, conn=conn)


@router.patch("/{agenda_id}")
def update_agenda(agenda_id: int, body: AgendaPatch, request: Request, user: dict = Depends(get_staff_user)):  # noqa: C901, PLR0912, PLR0915
    with pool.connection() as conn, conn.transaction():
        prev = conn.execute(
            "SELECT status, finalized_at, minutes_status, title, body, meeting_date, meeting_time "
            "FROM agendas WHERE id = %s FOR UPDATE",
            (agenda_id,),
        ).fetchone()
        if not prev:
            raise HTTPException(status_code=404, detail="Agenda not found")
        prev_status, prev_finalized_at, prev_minutes_status = prev[0], prev[1], prev[2]

        prefs = load_preferences(conn) if (body.body is not None or body.status is not None) else None
        # An agenda may keep a body that has since been removed from the preferences.
        if body.body is not None and body.body.strip() != prev[4] and body.body.strip() not in prefs["bodies"]:
            raise HTTPException(
                status_code=400, detail="Body must be one of the configured agenda bodies"
            )
        next_status = body.status.strip() if body.status is not None else None
        cat_map = {c["name"]: c for c in prefs["categories"]} if prefs else {}
        if next_status and next_status not in cat_map:
            raise HTTPException(
                status_code=400, detail="Category must be one of the configured agenda categories"
            )
        is_next_final = bool(
            next_status
            and (cat_map.get(next_status, {}).get("warn_on_leave") or next_status.lower().startswith("finalized"))
        )
        is_prev_final = bool(
            prev_finalized_at is not None
            or (
                prev_status
                and (cat_map.get(prev_status, {}).get("warn_on_leave") or prev_status.lower().startswith("finalized"))
            )
        )
        set_finalized = is_next_final and not is_prev_final
        clear_finalized = is_prev_final and (next_status is not None) and (not is_next_final)
        if clear_finalized and user.get("role") != "admin":
            raise HTTPException(status_code=403, detail="Only an administrator can un-finalize a finalized agenda")
        if prev_minutes_status == "approved" and user.get("role") != "admin":
            if body.minutes_status is not None and body.minutes_status != "approved":
                raise HTTPException(status_code=403, detail="Only an administrator can revert approved minutes")
            if body.minutes_notes is not None or body.minutes_attendance is not None:
                raise HTTPException(status_code=403, detail="Only an administrator can modify approved minutes")
        media_url, media_type = validate_media(body.media_url, body.media_type)
        prev_media = media_row(conn, agenda_id)
        new_url = prev_media[0] if media_url is None else media_url
        url_changed = new_url != prev_media[0]
        captions_confirmed = body.media_captions_confirmed
        if url_changed and captions_confirmed is None:
            # A confirmation covers one recording only.
            captions_confirmed = False
        set_sched_pub = body.scheduled_publish_at is not None
        sched_pub_dt = None
        if set_sched_pub and body.scheduled_publish_at.strip():
            try:
                sched_pub_dt = datetime.fromisoformat(body.scheduled_publish_at.strip().replace("Z", "+00:00"))
                if sched_pub_dt.tzinfo is None:
                    sched_pub_dt = sched_pub_dt.replace(tzinfo=UTC)
            except ValueError:
                raise HTTPException(status_code=400, detail="scheduled_publish_at must be an ISO-8601 date/time") from None
            require_image_descriptions(conn, agenda_id)
        new_details = {
            "title": (body.title or "").strip() or prev[3],
            "governing body": body.body.strip() if body.body is not None else prev[4],
            "meeting date": body.meeting_date or prev[5],
            "meeting time": body.meeting_time.strip() if body.meeting_time is not None else prev[6],
        }
        if prev_minutes_status == "approved" and user.get("role") != "admin" and tuple(new_details.values()) != tuple(prev[3:7]):
            # These details are printed at the top of the approved minutes.
            raise HTTPException(status_code=403, detail="Only an administrator can modify approved minutes")
        amended = [
            f"{label}: {old or '(none)'} → {new or '(none)'}"
            for (label, new), old in zip(new_details.items(), prev[3:7], strict=True)
            if new != old
        ] if is_prev_final and not clear_finalized else []
        row = conn.execute(
            "UPDATE agendas SET "
            "title = COALESCE(%s, title), "
            "body = COALESCE(%s, body), "
            "meeting_date = COALESCE(%s, meeting_date), "
            "meeting_time = COALESCE(%s, meeting_time), "
            "status = COALESCE(%s, status), "
            "finalized_at = CASE WHEN %s THEN NULL ELSE finalized_at END, "
            "amended_at = CASE WHEN %s THEN NULL WHEN %s THEN now() ELSE amended_at END, "
            "scheduled_publish_at = CASE WHEN %s THEN %s ELSE scheduled_publish_at END, "
            "minutes_attendance = COALESCE(%s, minutes_attendance), "
            "minutes_notes = COALESCE(%s, minutes_notes), "
            "media_url = COALESCE(%s, media_url), "
            "media_type = COALESCE(%s, media_type), "
            "minutes_status = COALESCE(%s, minutes_status), "
            "media_transcript = COALESCE(%s, media_transcript), "
            "media_captions_confirmed = COALESCE(%s, media_captions_confirmed), "
            # Caption timings belong to the old recording.
            "media_captions_vtt = CASE WHEN %s THEN '' ELSE media_captions_vtt END, "
            "media_captions_name = CASE WHEN %s THEN '' ELSE media_captions_name END, "
            "updated_at = now() "
            "WHERE id = %s RETURNING id",
            (
                (body.title.strip() or None) if body.title is not None else None,
                body.body.strip() if body.body is not None else None,
                body.meeting_date,
                body.meeting_time.strip() if body.meeting_time is not None else None,
                None if set_finalized else next_status,
                clear_finalized,
                clear_finalized,
                bool(amended),
                set_sched_pub,
                sched_pub_dt,
                body.minutes_attendance.strip() if body.minutes_attendance is not None else None,
                body.minutes_notes.strip() if body.minutes_notes is not None else None,
                media_url,
                media_type,
                body.minutes_status,
                body.media_transcript.strip() if body.media_transcript is not None else None,
                captions_confirmed,
                url_changed and bool(prev_media[0]),
                url_changed and bool(prev_media[0]),
                agenda_id,
            ),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Agenda not found")
        # Already public (or about to be): a new recording needs its text alternative now, and a
        # ready one cannot be made unready. Recordings published before this rule stay editable.
        scheduled = conn.execute(
            "SELECT scheduled_publish_at IS NOT NULL FROM agendas WHERE id = %s", (agenda_id,)
        ).fetchone()[0]
        if (is_prev_final and not clear_finalized) or scheduled:
            now_media = media_row(conn, agenda_id)
            problem = media_text_problem(*now_media)
            media_changed = url_changed or now_media[1] != prev_media[1]
            if problem and (media_changed or set_sched_pub or not media_text_problem(*prev_media)):
                raise HTTPException(status_code=400, detail=problem)
        if amended:
            log_agenda_event(conn, agenda_id, "details_amended", user["username"], "; ".join(amended))
            record_audit(
                user["username"], "agenda.details_amended", "agendas", agenda_id,
                f"Amended finalized agenda #{agenda_id}: {'; '.join(amended)}", conn=conn,
            )
        if set_finalized:
            finalize_agenda(conn, agenda_id, user, status=next_status)
        elif next_status is not None and next_status != prev_status:
            action = f"moved to {next_status}" if next_status else f"removed from {prev_status}"
            log_agenda_event(conn, agenda_id, action, user["username"])
        loaded = load_agenda(conn, agenda_id)
        if set_finalized:
            notify_agenda_finalized(loaded, user, request, conn=conn)
    if set_finalized:
        prewarm_agenda_pdfs(agenda_id)
    if clear_finalized:
        record_audit(user["username"], "agenda.unfinalized", "agendas", agenda_id, f"Un-finalized agenda '{loaded['title']}'")
    if body.minutes_status is not None and body.minutes_status != prev_minutes_status:
        if body.minutes_status == "approved":
            record_audit(user["username"], "agenda.minutes_approved", "agendas", agenda_id, f"Approved minutes for '{loaded['title']}'")
        elif prev_minutes_status == "approved":
            record_audit(user["username"], "agenda.minutes_reverted", "agendas", agenda_id, f"Reverted approved minutes for '{loaded['title']}' to '{body.minutes_status}'")
    return loaded


def run_scheduled_publishing(request: Request | None = None) -> int:
    """Auto-finalize agendas whose scheduled_publish_at timestamp has arrived."""
    if is_demo_mode() or not is_module_enabled("agendas"):
        return 0
    system = {"username": "system"}
    published = []
    with pool.connection() as conn, conn.transaction():
        due = conn.execute(
            "SELECT id FROM agendas WHERE scheduled_publish_at IS NOT NULL AND scheduled_publish_at <= now() "
            "AND finalized_at IS NULL ORDER BY id FOR UPDATE SKIP LOCKED"
        ).fetchall()
        for (agenda_id,) in due:
            # Never hold back a scheduled posting: meeting notice deadlines apply. Staff are
            # asked for image descriptions when they set the schedule.
            agenda, newly_finalized = finalize_agenda(conn, agenda_id, system, require_descriptions=False)
            log_agenda_event(conn, agenda_id, "scheduled_publish", "system", "Auto-published on schedule")
            if newly_finalized:
                published.append(agenda)
            else:
                # Already in a finalized category, but never stamped: record it so it is not picked up again.
                conn.execute(
                    "UPDATE agendas SET finalized_at = now(), scheduled_publish_at = NULL WHERE id = %s", (agenda_id,)
                )
        for agenda in published:
            notify_agenda_finalized(agenda, system, request, conn=conn)
    for agenda in published:
        prewarm_agenda_pdfs(agenda["id"])
    return len(due)


@router.post("/{agenda_id}/clone", status_code=201)
def clone_agenda(agenda_id: int, user: dict = Depends(get_staff_user)):
    with pool.connection() as conn, conn.transaction():
        src = conn.execute(
            "SELECT title, body, meeting_date, meeting_time FROM agendas WHERE id = %s",
            (agenda_id,),
        ).fetchone()
        if not src:
            raise HTTPException(status_code=404, detail="Agenda not found")
        prefs = load_preferences(conn)
        default_status = prefs["categories"][0]["name"] if prefs.get("categories") else "In-Progress Agendas"
        new_row = conn.execute(
            "INSERT INTO agendas (title, body, meeting_date, meeting_time, status, created_by) "
            "VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
            (f"Copy of {src[0]}", src[1], src[2], src[3], default_status, user["id"]),
        ).fetchone()
        new_id = new_row[0]
        items = conn.execute(
            "SELECT position, title, description, section, presenter, recommended_motion, fiscal_impact "
            "FROM agenda_items WHERE agenda_id = %s ORDER BY position, id",
            (agenda_id,),
        ).fetchall()
        for it in items:
            conn.execute(
                "INSERT INTO agenda_items "
                "(agenda_id, position, title, description, section, presenter, recommended_motion, fiscal_impact) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                (new_id, it[0], it[1], it[2], it[3], it[4], it[5], it[6]),
            )
        log_agenda_event(conn, new_id, "cloned", user["username"], f"Cloned from agenda #{agenda_id}")
        loaded = load_agenda(conn, new_id)
    record_audit(user["username"], "agenda.cloned", "agendas", str(new_id), f"Cloned agenda #{agenda_id} as '{src[0]}'")
    return loaded


@router.post("/{agenda_id}/save-template", status_code=201)
def save_agenda_as_template(
    agenda_id: int, body: SaveTemplateIn, user: dict = Depends(get_staff_user)
):
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Template name is required")
    with pool.connection() as conn:
        ag = conn.execute(
            "SELECT body, meeting_time FROM agendas WHERE id = %s", (agenda_id,)
        ).fetchone()
        if not ag:
            raise HTTPException(status_code=404, detail="Agenda not found")
        items = conn.execute(
            "SELECT title, description, section, presenter, recommended_motion, fiscal_impact "
            "FROM agenda_items WHERE agenda_id = %s ORDER BY position, id",
            (agenda_id,),
        ).fetchall()
        tpl_items = [
            {
                "title": r[0],
                "description": r[1],
                "section": r[2],
                "presenter": r[3],
                "recommended_motion": r[4],
                "fiscal_impact": r[5],
            }
            for r in items
        ]
        row = conn.execute(
            "INSERT INTO agenda_templates (name, body, meeting_time, items) "
            "VALUES (%s, %s, %s, %s::jsonb) RETURNING id",
            (name, ag[0], ag[1], json.dumps(tpl_items)),
        ).fetchone()
    record_audit(user["username"], "agenda.template_saved", "agendas", str(agenda_id), f"Saved agenda #{agenda_id} as template '{name}'")
    return {"id": row[0], "name": name, "item_count": len(tpl_items)}


@router.delete("/{agenda_id}")
def delete_agenda(agenda_id: int, user: dict = Depends(get_staff_user)):  # noqa: C901, PLR0912
    require_not_demo_mode("Deleting agendas")
    with pool.connection() as conn, conn.transaction():
        ag = conn.execute(
            "SELECT title, body, meeting_date, uploaded_packet_key, uploaded_minutes_key, "
            "       status, finalized_at, minutes_status "
            "FROM agendas WHERE id = %s FOR UPDATE",
            (agenda_id,),
        ).fetchone()
        if not ag:
            raise HTTPException(status_code=404, detail="Agenda not found")
        ag_title, ag_body, ag_date, pkt_key, min_key, ag_status, ag_finalized_at, ag_minutes_status = ag
        is_finalized = bool(ag_finalized_at is not None or (ag_status or "").lower().startswith("finalized"))
        if (is_finalized or ag_minutes_status == "approved") and user.get("role") != "admin":
            raise HTTPException(
                status_code=403,
                detail="Only an administrator can delete a finalized agenda or approved minutes",
            )
        recover_folder = f"From: {ag_title}" + (f" ({ag_date.isoformat()})" if ag_date else "")

        items = conn.execute(
            "SELECT id, title, description, source_item_id "
            "FROM agenda_items WHERE agenda_id = %s ORDER BY position, id",
            (agenda_id,),
        ).fetchall()

        unique_ids: list[int] = []
        dup_ids: list[int] = []
        for iid, ititle, idesc, src_iid in items:
            has_link = False
            if src_iid is not None:
                has_link = bool(
                    conn.execute(
                        "SELECT 1 FROM agenda_items "
                        "WHERE id = %s AND (agenda_id IS NULL OR agenda_id <> %s)",
                        (src_iid, agenda_id),
                    ).fetchone()
                )
            if not has_link:
                has_link = bool(
                    conn.execute(
                        "SELECT 1 FROM agenda_items "
                        "WHERE source_item_id = %s AND (agenda_id IS NULL OR agenda_id <> %s)",
                        (iid, agenda_id),
                    ).fetchone()
                )
            if not has_link:
                has_link = bool(
                    conn.execute(
                        "SELECT 1 FROM agenda_items "
                        "WHERE (agenda_id IS NULL OR agenda_id <> %s) "
                        "  AND lower(trim(title)) = lower(trim(%s)) "
                        "  AND trim(description) = trim(%s)",
                        (agenda_id, ititle or "", idesc or ""),
                    ).fetchone()
                )
            if has_link:
                dup_ids.append(iid)
            else:
                unique_ids.append(iid)

        keys: list[str] = []
        if dup_ids:
            keys = [
                r[0]
                for r in conn.execute(
                    "SELECT object_key FROM agenda_documents WHERE agenda_item_id = ANY(%s)",
                    (dup_ids,),
                ).fetchall()
            ]
        if pkt_key:
            keys.append(pkt_key)
        if min_key:
            keys.append(min_key)

        if unique_ids:
            next_pos = conn.execute(
                "SELECT COALESCE(MAX(position), 0) FROM agenda_items WHERE agenda_id IS NULL"
            ).fetchone()[0]
            for offset, iid in enumerate(unique_ids, start=1):
                conn.execute(
                    "UPDATE agenda_items SET "
                    "agenda_id = NULL, "
                    "position = %s, "
                    "folder = %s, "
                    "target_body = CASE WHEN target_body = '' THEN %s ELSE target_body END, "
                    "todo_status = CASE WHEN todo_status = '' THEN 'open' ELSE todo_status END, "
                    "source_agenda_id = NULL "
                    "WHERE id = %s",
                    (next_pos + offset, recover_folder, ag_body or "", iid),
                )

        conn.execute("DELETE FROM agendas WHERE id = %s", (agenda_id,))
        record_audit(
            user["username"],
            "agenda.deleted",
            "agendas",
            str(agenda_id),
            f"Deleted agenda '{ag_title}'",
            conn=conn,
        )

    remove_storage_objects(keys)
    return {
        "deleted": True,
        "id": agenda_id,
        "moved_to_backlog": len(unique_ids),
        "folder": recover_folder if unique_ids else "",
    }
