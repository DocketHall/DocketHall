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

"""Public speaker sign-up queue and Live Electronic Voting Board endpoints."""

import hashlib
import secrets
import threading
import time
from typing import Literal
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field, field_validator

from ...civic_time import clock_in_words
from ...dates import in_words
from ...audit import record_audit
from ...confirm_pages import email_link_page
from ...auth.config import require_not_demo_mode
from ...auth.sessions import current_user
from ...email_addresses import validate_optional_email
from ...field_errors import field_error
from ...db import pool
from ...mail import email_base_url, send_direct_email, send_notification_email
from ...phone_numbers import validate_phone_field
from ...public_limits import client_key
from ...public_names import comment_display_name, public_author_name
from ...rate_limit import check_public_confirm_email_rate_limit, get_client_ip
from ...registry import require_public_card_enabled
from ...tenancy import get_current_tenant_slug
from ...rows import Conn, Row, returned_row
from .helpers import is_council_finalized, get_staff_user
from .participation import SIGNUP_CLOSED, meeting_of, speakers_open
from .answers import LiveBoardOut, PublicSpeakerOut
from .member_names import with_public_names

router = APIRouter()


class PublicSpeakerIn(BaseModel):
    agenda_item_id: int | None = None
    speaker_name: str = Field(..., min_length=1, max_length=140)
    organization: str = Field("", max_length=160)
    email: str = Field("", max_length=200)
    phone: str = Field("", max_length=60)
    stance: Literal["in_favor", "opposed", "neutral"] = "neutral"
    topic_note: str = Field("", max_length=500)

    @field_validator("email")
    @classmethod
    def _check_email(cls, v: str) -> str:
        return validate_optional_email(v)

    _check_phone = field_validator("phone")(validate_phone_field)


class StaffSpeakerIn(PublicSpeakerIn):
    speaking_seconds: int = Field(180, ge=30, le=1800)


class SpeakerPatch(BaseModel):
    status: Literal["waiting", "speaking", "completed", "skipped", "cancelled"] | None = None
    queue_order: int | None = Field(None, ge=1, le=10000)
    speaking_seconds: int | None = Field(None, ge=30, le=1800)


class LiveBoardPatch(BaseModel):
    live_item_id: int | None = None
    live_board_active: bool | None = None


def _row_to_speaker(r, include_contact: bool = False) -> dict:
    out = {
        "id": r["id"],
        "agenda_id": r["agenda_id"],
        "agenda_item_id": r["agenda_item_id"],
        "speaker_name": r["speaker_name"] if include_contact else public_author_name(r["speaker_name"]),
        "organization": r["organization"],
        "stance": r["stance"],
        "topic_note": r["topic_note"],
        "queue_order": r["queue_order"],
        "queue_place": r["queue_place"],
        "status": r["status"],
        "speaking_seconds": r["speaking_seconds"],
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        "item_title": r["item_title"],
        "item_position": r["item_position"],
    }
    if include_contact:
        out["email"] = r["email"]
        out["phone"] = r["phone"]
    else:
        # Nobody has read what a resident typed until the clerk calls them up, and the note is only for the clerk.
        del out["topic_note"]
        if not r["added_by_staff"] and r["status"] not in ("speaking", "completed"):
            out["organization"] = ""
    return out


_SPEAKER_SELECT = (
    "SELECT s.id, s.agenda_id, s.agenda_item_id, s.speaker_name, s.organization, "
    "s.email, s.phone, s.stance, s.topic_note, s.queue_order, s.status, "
    "s.speaking_seconds, s.created_at, s.client_key = '' AS added_by_staff, COALESCE(i.title, '') AS item_title, i.position AS item_position, "
    # 1 for whoever speaks now or next. Nobody has a place once they spoke, were skipped or cancelled.
    "CASE WHEN s.status IN ('speaking', 'waiting') THEN (SELECT COUNT(*) FROM agenda_speakers a "
    "WHERE a.agenda_id = s.agenda_id AND a.status IN ('speaking', 'waiting') "
    "AND (a.status = 'waiting', a.queue_order, a.id) <= (s.status = 'waiting', s.queue_order, s.id)) END AS queue_place "
    "FROM agenda_speakers s "
    "LEFT JOIN agenda_items i ON i.id = s.agenda_item_id AND i.agenda_id = s.agenda_id "
)


def _tally_roll_call(roll_call: list) -> dict:
    ayes = nays = abstains = 0
    for entry in roll_call or []:
        if not isinstance(entry, dict):
            continue
        v = str(entry.get("vote") or "").lower()
        if v == "aye":
            ayes += 1
        elif v == "nay":
            nays += 1
        elif v == "abstain":
            abstains += 1
    return {"aye": ayes, "nay": nays, "abstain": abstains}


@router.get(
    "/public/{agenda_id}/speakers", dependencies=[Depends(require_public_card_enabled("agendas"))],
    response_model=list[PublicSpeakerOut],
    response_model_exclude_unset=True,
)
def list_public_speakers(agenda_id: int, response: Response):
    """Publicly list the speaker sign-up queue for a published agenda."""
    with pool.connection() as conn:
        if not is_council_finalized(conn, agenda_id):
            raise HTTPException(status_code=404, detail="Agenda not found")
        rows = conn.execute(
            _SPEAKER_SELECT
            + "WHERE s.agenda_id = %s AND s.status != 'cancelled' "
            "ORDER BY CASE s.status WHEN 'speaking' THEN 0 WHEN 'waiting' THEN 1 ELSE 2 END, s.queue_order ASC, s.id ASC",
            (agenda_id,),
        ).fetchall()
    response.headers["Cache-Control"] = "public, max-age=3, stale-while-revalidate=5"
    response.headers["Vary"] = "Host"
    return [_row_to_speaker(r, include_contact=False) for r in rows]


MAX_PUBLIC_SPEAKERS_PER_AGENDA = 200
MAX_PUBLIC_SPEAKERS_PER_CLIENT = 10
# Once the list is full, a connection with fewer than this may still sign up, so a flood does not close it to others.
MAX_PUBLIC_SPEAKERS_PER_CLIENT_WHEN_FULL = 3
_SPEAKER_NOTIFY_COOLDOWN_SECONDS = 300.0
_SPEAKER_NOTIFY_LAST: dict[tuple[str, int], float] = {}
_SPEAKER_NOTIFY_LOCK = threading.Lock()


def _should_send_speaker_notification(agenda_id: int) -> bool:
    now = time.monotonic()
    key = (get_current_tenant_slug() or "default", agenda_id)
    with _SPEAKER_NOTIFY_LOCK:
        last = _SPEAKER_NOTIFY_LAST.get(key)
        if last is not None and now - last < _SPEAKER_NOTIFY_COOLDOWN_SECONDS:
            return False
        _SPEAKER_NOTIFY_LAST[key] = now
        return True


def _require_signup_open(conn: Conn, agenda_id: int) -> None:
    """Refuse unless the agenda is published and its meeting day has not passed."""
    if not is_council_finalized(conn, agenda_id):
        raise HTTPException(status_code=404, detail="Agenda not found")
    if not speakers_open(conn, meeting_of(conn, agenda_id)[0]):
        raise HTTPException(status_code=409, detail=SIGNUP_CLOSED)


@router.post(
    "/public/{agenda_id}/speakers", status_code=201, dependencies=[Depends(require_public_card_enabled("agendas"))],
    response_model=PublicSpeakerOut,
    response_model_exclude_unset=True,
)
def public_speaker_signup(agenda_id: int, body: PublicSpeakerIn, request: Request):
    """Allow a resident to sign up for public comment on a published agenda."""
    if not body.speaker_name.strip():
        raise HTTPException(status_code=400, detail="Speaker name is required")
    if not body.email.strip() and not body.phone.strip():
        raise field_error("Give an email address or a phone number, so that the city can reach you.", "email", "phone")
    user = current_user(request) or {}
    with pool.connection() as conn, conn.transaction():
        _require_signup_open(conn, agenda_id)
        try:
            name = comment_display_name(conn, user, body.speaker_name)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        conn.execute("SELECT id FROM agendas WHERE id = %s FOR UPDATE", (agenda_id,))
        client = client_key(get_client_ip(request), f"agenda-speaker:{agenda_id}")
        counts = returned_row(conn.execute(
            "SELECT COUNT(*) AS speakers, COUNT(*) FILTER (WHERE client_key = %s) AS client_speakers "
            "FROM agenda_speakers WHERE agenda_id = %s AND status != 'cancelled'",
            (client, agenda_id),
        ))
        speaker_cnt, client_cnt = counts["speakers"], counts["client_speakers"]
        if speaker_cnt >= MAX_PUBLIC_SPEAKERS_PER_AGENDA and client_cnt >= MAX_PUBLIC_SPEAKERS_PER_CLIENT_WHEN_FULL:
            raise HTTPException(status_code=429, detail="Public speaker sign-up limit reached for this agenda")
        if client_cnt >= MAX_PUBLIC_SPEAKERS_PER_CLIENT:
            raise HTTPException(
                status_code=429,
                detail="Too many people have signed up from this connection. Please contact the clerk to add more speakers.",
            )
        if body.agenda_item_id is not None:
            it = conn.execute(
                "SELECT 1 FROM agenda_items WHERE id = %s AND agenda_id = %s",
                (body.agenda_item_id, agenda_id),
            ).fetchone()
            if not it:
                raise HTTPException(status_code=400, detail="Selected agenda item does not belong to this agenda")
        # The same name with the same address or number, still waiting, is the same person pressing twice.
        if conn.execute(
            "SELECT 1 FROM agenda_speakers WHERE agenda_id = %s AND agenda_item_id IS NOT DISTINCT FROM %s "
            "AND status IN ('waiting', 'speaking') AND LOWER(speaker_name) = LOWER(%s) "
            "AND ((email <> '' AND LOWER(email) = LOWER(%s)) OR (phone <> '' AND phone = %s))",
            (agenda_id, body.agenda_item_id, name, body.email.strip(), body.phone.strip()),
        ).fetchone():
            raise HTTPException(status_code=409, detail="You are already signed up to speak on this.")
        next_ord = returned_row(conn.execute(
            "SELECT COALESCE(MAX(queue_order), 0) + 1 FROM agenda_speakers WHERE agenda_id = %s",
            (agenda_id,),
        ))[0]
        row = returned_row(conn.execute(
            "INSERT INTO agenda_speakers "
            "(agenda_id, agenda_item_id, speaker_name, organization, email, phone, stance, topic_note, queue_order, status, client_key) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'waiting', %s) RETURNING id",
            (
                agenda_id,
                body.agenda_item_id,
                name,
                body.organization.strip(),
                body.email.strip(),
                body.phone.strip(),
                body.stance,
                body.topic_note.strip(),
                next_ord,
                client,
            ),
        ))
        cancel_token = secrets.token_urlsafe(32)
        conn.execute("UPDATE agenda_speakers SET cancel_token_hash = %s WHERE id = %s", (_hash_token(cancel_token), row["id"]))
        held = _confirm_to_speaker(conn, agenda_id, body.email.strip(), cancel_token)
        full = conn.execute(_SPEAKER_SELECT + "WHERE s.id = %s", (row["id"],)).fetchone()
        if _should_send_speaker_notification(agenda_id):
            send_notification_email(
                "agendas_speaker_signup",
                f"[DocketHall] New Speaker Sign-up: {name}",
                f"Agenda #{agenda_id}\nSpeaker: {name}\nStance: {body.stance}\nTopic: {body.topic_note.strip() or 'General'}",
                link_path=f"/app#agendas/{agenda_id}/live",
                request=request,
                conn=conn,
            )
    return {
        **_row_to_speaker(full, include_contact=False), "cancel_token": cancel_token,
        **({"receipt_held_back": True} if held else {}),
    }


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.strip().encode()).hexdigest()


def _cancel_path(token: str) -> str:
    return f"/api/agendas/public/speaker-signups/cancel?{urlencode({'token': token.strip()})}"


def _confirm_to_speaker(conn: Conn, agenda_id: int, email: str, token: str) -> bool:
    """Confirm the sign-up, with the way to take it back.

    Anyone can type someone else's address, so this repeats nothing that was typed and is limited for each address.
    True when that limit held the message back.
    """
    base = email_base_url()
    if not email:
        return False
    if not check_public_confirm_email_rate_limit(email, "speaker"):
        return True
    meeting = returned_row(conn.execute("SELECT title, meeting_date, meeting_time FROM agendas WHERE id = %s", (agenda_id,)))
    when = ", ".join(part for part in (in_words(meeting["meeting_date"]), clock_in_words(meeting["meeting_time"])) if part)
    cancel = f"\n\nIf you will not speak, open this link and press Cancel My Sign-Up: {base}{_cancel_path(token)}" if base else ""
    send_direct_email(
        [email],
        "[DocketHall] You are signed up to speak",
        f"You are signed up to speak at {meeting['title']}{f' on {when}' if when else ''}. "
        f"Come to the meeting and wait to be called.{cancel}",
        conn=conn,
    )
    return False


def _signup(conn: Conn, token: str, *, lock: bool = False) -> Row | None:
    """The sign-up this cancel link is for, while it is still waiting to be called."""
    return conn.execute(
        "SELECT s.id, a.title FROM agenda_speakers s JOIN agendas a ON a.id = s.agenda_id "
        "WHERE s.cancel_token_hash = %s AND s.status = 'waiting'" + (" FOR UPDATE OF s" if lock else ""),
        (_hash_token(token),),
    ).fetchone()


def _nothing_to_cancel():
    return email_link_page(
        "Nothing to Cancel",
        "This sign-up was already cancelled, or the speaker has been called. Contact the clerk if this is wrong.",
        status_code=404,
    )


@router.get("/public/speaker-signups/cancel", response_class=HTMLResponse)
def cancel_signup_page(token: str = Query(..., min_length=8, max_length=128)):
    with pool.connection() as conn:
        found = _signup(conn, token)
    if not found:
        return _nothing_to_cancel()
    return email_link_page(
        "Cancel Speaker Sign-Up",
        f"Cancel your sign-up to speak at {found['title']}?",
        action=_cancel_path(token),
        button="Cancel My Sign-Up",
    )


@router.post("/public/speaker-signups/cancel", response_class=HTMLResponse)
def cancel_signup(token: str = Query(..., min_length=8, max_length=128)):
    require_not_demo_mode("Cancelling a speaker sign-up")
    with pool.connection() as conn, conn.transaction():
        found = _signup(conn, token, lock=True)
        if found:
            conn.execute("UPDATE agenda_speakers SET status = 'cancelled', updated_at = now() WHERE id = %s", (found["id"],))
    # The page reads the city's name on its own connection, so it is built after this one is given back.
    if not found:
        return _nothing_to_cancel()
    return email_link_page("Sign-Up Cancelled", f"You are no longer signed up to speak at {found['title']}.")


@router.get(
    "/public/{agenda_id}/live-board", dependencies=[Depends(require_public_card_enabled("agendas"))],
    response_model=LiveBoardOut,
    response_model_exclude_unset=True,
)
def get_public_live_board(agenda_id: int, response: Response):
    """Return live meeting item, roll-call vote tally, and speaker queue for the public Live Voting Board."""
    with pool.connection() as conn:
        if not is_council_finalized(conn, agenda_id):
            raise HTTPException(status_code=404, detail="Agenda not found")
        ag = conn.execute(
            "SELECT id, title, meeting_date, meeting_time, status, live_item_id, live_board_active, minutes_status "
            "FROM agendas WHERE id = %s",
            (agenda_id,),
        ).fetchone()
        if not ag:
            raise HTTPException(status_code=404, detail="Agenda not found")

        item_rows = conn.execute(
            "SELECT id, position, title, section, recommended_motion, minutes_action, "
            "minutes_motion_by, minutes_second_by, minutes_vote, minutes_roll_call "
            "FROM agenda_items WHERE agenda_id = %s ORDER BY position ASC, id ASC",
            (agenda_id,),
        ).fetchall()
        speaker_rows = conn.execute(
            _SPEAKER_SELECT
            + "WHERE s.agenda_id = %s AND s.status IN ('speaking', 'waiting') "
            "ORDER BY CASE s.status WHEN 'speaking' THEN 0 ELSE 1 END, s.queue_order ASC, s.id ASC",
            (agenda_id,),
        ).fetchall()
        # Recorded votes are draft minutes: public only while the board is broadcasting or once approved.
        show_votes = bool(ag["live_board_active"]) or ag["minutes_status"] == "approved"
        items = with_public_names(conn, [dict(zip(r.keys(), r, strict=True)) for r in item_rows]) if show_votes else item_rows

    items_summary = []
    active_item = None
    live_item_id = ag["live_item_id"]
    for item_row in items:
        r: Row | dict = item_row
        if not show_votes:
            shown = ("id", "position", "title", "section", "recommended_motion")
            r = {**{name: r[name] for name in shown}, "minutes_action": "", "minutes_motion_by": "",
                 "minutes_second_by": "", "minutes_vote": "", "minutes_roll_call": []}
        stored = r["minutes_roll_call"] if isinstance(r["minutes_roll_call"], list) else []
        rc = [entry for entry in stored if isinstance(entry, dict)]
        it_obj = {
            "id": r["id"],
            "position": r["position"],
            "title": r["title"],
            "section": r["section"] or "",
            "recommended_motion": r["recommended_motion"] or "",
            "minutes_action": r["minutes_action"] or "",
            "minutes_motion_by": r["minutes_motion_by"] or "",
            "minutes_second_by": r["minutes_second_by"] or "",
            "minutes_vote": r["minutes_vote"] or "",
            "minutes_roll_call": rc,
            "tally": _tally_roll_call(rc),
        }
        items_summary.append({
            "id": it_obj["id"],
            "position": it_obj["position"],
            "title": it_obj["title"],
            "minutes_action": it_obj["minutes_action"],
            "minutes_vote": it_obj["minutes_vote"],
        })
        # Show the first item until the clerk selects one.
        if active_item is None or it_obj["id"] == live_item_id:
            active_item = it_obj

    speakers = [_row_to_speaker(r, include_contact=False) for r in speaker_rows]
    active_speaker = next((s for s in speakers if s["status"] == "speaking"), None)
    waiting_speakers = [s for s in speakers if s["status"] == "waiting"]

    response.headers["Cache-Control"] = "public, max-age=3, stale-while-revalidate=5"
    response.headers["Vary"] = "Host"
    return {
        "agenda_id": ag["id"],
        "agenda_title": ag["title"],
        "meeting_date": ag["meeting_date"] or "",
        "meeting_time": ag["meeting_time"] or "",
        "live_board_active": bool(ag["live_board_active"]),
        "live_item_id": live_item_id,
        "active_item": active_item,
        "active_speaker": active_speaker,
        "waiting_speakers": waiting_speakers,
        "items_summary": items_summary,
    }


@router.get("/{agenda_id}/speakers")
def list_staff_speakers(agenda_id: int, _: dict = Depends(get_staff_user)):
    with pool.connection() as conn:
        rows = conn.execute(
            _SPEAKER_SELECT
            + "WHERE s.agenda_id = %s "
            "ORDER BY CASE s.status WHEN 'speaking' THEN 0 WHEN 'waiting' THEN 1 ELSE 2 END, s.queue_order ASC, s.id ASC",
            (agenda_id,),
        ).fetchall()
    return [_row_to_speaker(r, include_contact=True) for r in rows]


@router.post("/{agenda_id}/speakers", status_code=201)
def add_staff_speaker(agenda_id: int, body: StaffSpeakerIn, user: dict = Depends(get_staff_user)):
    name = " ".join(body.speaker_name.split())
    if not name:
        raise HTTPException(status_code=400, detail="Speaker name is required")
    with pool.connection() as conn, conn.transaction():
        if not conn.execute("SELECT 1 FROM agendas WHERE id = %s", (agenda_id,)).fetchone():
            raise HTTPException(status_code=404, detail="Agenda not found")
        if body.agenda_item_id is not None:
            it = conn.execute(
                "SELECT 1 FROM agenda_items WHERE id = %s AND agenda_id = %s",
                (body.agenda_item_id, agenda_id),
            ).fetchone()
            if not it:
                raise HTTPException(status_code=400, detail="Selected agenda item does not belong to this agenda")
        next_ord = returned_row(conn.execute(
            "SELECT COALESCE(MAX(queue_order), 0) + 1 FROM agenda_speakers WHERE agenda_id = %s",
            (agenda_id,),
        ))[0]
        row = returned_row(conn.execute(
            "INSERT INTO agenda_speakers "
            "(agenda_id, agenda_item_id, speaker_name, organization, email, phone, stance, topic_note, queue_order, speaking_seconds, status) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'waiting') RETURNING id",
            (
                agenda_id,
                body.agenda_item_id,
                name,
                body.organization.strip(),
                body.email.strip(),
                body.phone.strip(),
                body.stance,
                body.topic_note.strip(),
                next_ord,
                body.speaking_seconds,
            ),
        ))
        full = conn.execute(_SPEAKER_SELECT + "WHERE s.id = %s", (row["id"],)).fetchone()
    record_audit(user["username"], "agenda.speaker_add", "agendas", str(agenda_id), f"Added speaker {name} to agenda #{agenda_id}")
    return _row_to_speaker(full, include_contact=True)


@router.patch("/{agenda_id}/speakers/{speaker_id}")
def update_staff_speaker(
    agenda_id: int,
    speaker_id: int,
    body: SpeakerPatch,
    user: dict = Depends(get_staff_user),
):
    with pool.connection() as conn, conn.transaction():
        # Ensure only one speaker is 'speaking' at a time
        if body.status == "speaking":
            conn.execute(
                "UPDATE agenda_speakers SET status = 'completed', updated_at = now() "
                "WHERE agenda_id = %s AND status = 'speaking' AND id != %s",
                (agenda_id, speaker_id),
            )
        row = conn.execute(
            "UPDATE agenda_speakers SET "
            "status = COALESCE(%s, status), "
            "queue_order = COALESCE(%s, queue_order), "
            "speaking_seconds = COALESCE(%s, speaking_seconds), "
            "updated_at = now() "
            "WHERE id = %s AND agenda_id = %s RETURNING id",
            (body.status, body.queue_order, body.speaking_seconds, speaker_id, agenda_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Speaker not found")
        full = conn.execute(_SPEAKER_SELECT + "WHERE s.id = %s", (speaker_id,)).fetchone()
    record_audit(user["username"], "agenda.speaker_update", "agendas", str(agenda_id), f"Updated speaker #{speaker_id} ({body.status or 'edit'})")
    return _row_to_speaker(full, include_contact=True)


@router.delete("/{agenda_id}/speakers/{speaker_id}")
def delete_staff_speaker(agenda_id: int, speaker_id: int, user: dict = Depends(get_staff_user)):
    require_not_demo_mode("Deleting agenda speakers")
    with pool.connection() as conn:
        row = conn.execute(
            "DELETE FROM agenda_speakers WHERE id = %s AND agenda_id = %s RETURNING id",
            (speaker_id, agenda_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Speaker not found")
    record_audit(user["username"], "agenda.speaker_delete", "agendas", str(agenda_id), f"Removed speaker #{speaker_id}")
    return {"deleted": True, "id": speaker_id}


@router.patch("/{agenda_id}/live-board")
def update_live_board(
    agenda_id: int,
    body: LiveBoardPatch,
    user: dict = Depends(get_staff_user),
):
    """Set the active agenda item and broadcast status for the Live Electronic Voting Board."""
    with pool.connection() as conn:
        if body.live_item_id is not None:
            it = conn.execute(
                "SELECT 1 FROM agenda_items WHERE id = %s AND agenda_id = %s",
                (body.live_item_id, agenda_id),
            ).fetchone()
            if not it:
                raise HTTPException(status_code=400, detail="Item does not belong to this agenda")
        row = conn.execute(
            "UPDATE agendas SET live_item_id = CASE WHEN %s THEN %s ELSE live_item_id END, "
            "live_board_active = COALESCE(%s, live_board_active), updated_at = now() "
            "WHERE id = %s RETURNING id, live_item_id, live_board_active",
            ("live_item_id" in body.model_fields_set, body.live_item_id, body.live_board_active, agenda_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Agenda not found")
    record_audit(user["username"], "agenda.live_board", "agendas", str(agenda_id), f"Updated live board for agenda #{agenda_id}")
    return {"agenda_id": row["id"], "live_item_id": row["live_item_id"], "live_board_active": bool(row["live_board_active"])}
