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
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from ...refusals import Conflict, NotFound, Refusal, TooMany
from ...values.bounded_types import Email, Phone, RequiredText
from ...saving.ask_first import ask_to_delete
from ...values.civic_time import clock_in_words
from ...values.dates import in_words
from ...audit import record_audit
from ...messages.confirm_pages import email_link_page
from ...auth.config import require_not_demo_mode
from ...auth.sessions import current_user, in_person
from ...values.field_errors import require_contact
from ...db import pool
from ...messages.mail import email_base_url, send_notification_email
from ...limits.public_limits import client_key, may_email_staff
from ...people.public_names import comment_display_name, public_author_name
from ...limits.rate_limit import get_client_ip
from ...messages.receipts import send_receipt
from ...registry import require_public_card_enabled
from ...db.rows import Conn, Row
from . import meeting_queries, motion_queries, speaker_queries
from .finality import is_council_finalized
from .own_boards import get_agenda_manager
from .participation import SIGNUP_CANCELLED, SIGNUP_CLOSED, meeting_of, speakers_open
from .answers import LiveBoardOut, PublicSpeakerOut
from .member_names import with_public_names
from ...text.words import in_sentence, words_for
from ...answers import DeletedOut
from .staff_answers import AgendaSpeakerOut, StaffLiveBoardOut
from .values import SpeakerStance, SpeakerStatus

router = APIRouter()


class PublicSpeakerIn(BaseModel):
    agenda_item_id: int | None = None
    speaker_name: RequiredText = Field(..., max_length=140)
    organization: str = Field("", max_length=160)
    email: Email = ""
    phone: Phone = ""
    stance: SpeakerStance = "neutral"
    topic_note: str = Field("", max_length=500)



class StaffSpeakerIn(PublicSpeakerIn):
    speaking_seconds: int = Field(180, ge=30, le=1800)


class SpeakerPatch(BaseModel):
    status: SpeakerStatus | None = None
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
            raise NotFound("Agenda not found")
        rows = speaker_queries.speakers_not_cancelled(conn, agenda_id)
    response.headers["Cache-Control"] = "public, max-age=3, stale-while-revalidate=5"
    response.headers["Vary"] = "Host"
    return [_row_to_speaker(r, include_contact=False) for r in rows]


MAX_PUBLIC_SPEAKERS_PER_AGENDA = 200
MAX_PUBLIC_SPEAKERS_PER_CLIENT = 10
# Once the list is full, a connection with fewer than this may still sign up, so a flood does not close it to others.
MAX_PUBLIC_SPEAKERS_PER_CLIENT_WHEN_FULL = 3


def _require_signup_open(conn: Conn, agenda_id: int) -> None:
    """Refuse unless the agenda is published and its meeting day has not passed."""
    if not is_council_finalized(conn, agenda_id):
        raise NotFound("Agenda not found")
    meeting = meeting_of(conn, agenda_id)
    if not speakers_open(conn, meeting.day, meeting.cancelled):
        raise Conflict(SIGNUP_CANCELLED if meeting.cancelled else SIGNUP_CLOSED)


@router.post(
    "/public/{agenda_id}/speakers", status_code=201, dependencies=[Depends(require_public_card_enabled("agendas"))],
    response_model=PublicSpeakerOut,
    response_model_exclude_unset=True,
)
def public_speaker_signup(agenda_id: int, body: PublicSpeakerIn, request: Request):
    """Allow a resident to sign up for public comment on a published agenda."""
    require_contact(body.email, body.phone, "email", "phone")
    user = in_person(current_user(request)) or {}
    with pool.connection() as conn, conn.transaction():
        _require_signup_open(conn, agenda_id)
        name = comment_display_name(conn, user, body.speaker_name, "speaker_name")
        meeting_queries.lock_agenda_row(conn, agenda_id)
        client = client_key(get_client_ip(request), f"agenda-speaker:{agenda_id}")
        counts = speaker_queries.count_speakers(conn, agenda_id, client)
        speaker_cnt, client_cnt = counts["speakers"], counts["client_speakers"]
        if speaker_cnt >= MAX_PUBLIC_SPEAKERS_PER_AGENDA and client_cnt >= MAX_PUBLIC_SPEAKERS_PER_CLIENT_WHEN_FULL:
            raise TooMany("Public speaker sign-up limit reached for this agenda")
        if client_cnt >= MAX_PUBLIC_SPEAKERS_PER_CLIENT:
            raise TooMany(
                "Too many people have signed up from this connection. Please contact the clerk to add more speakers.",
            )
        if body.agenda_item_id is not None and not meeting_queries.item_is_on_agenda(conn, agenda_id, body.agenda_item_id):
            raise Refusal("Selected agenda item does not belong to this agenda")
        # The same name with the same address or number, still waiting, is the same person pressing twice.
        if speaker_queries.is_signed_up(
            conn, agenda_id, body.agenda_item_id, name=name, email=body.email, phone=body.phone
        ):
            raise Conflict("You are already signed up to speak on this.")
        next_ord = speaker_queries.next_queue_order(conn, agenda_id)
        speaker_id = speaker_queries.insert_speaker(conn, {
            "agenda_id": agenda_id,
            "agenda_item_id": body.agenda_item_id,
            "speaker_name": name,
            "organization": body.organization.strip(),
            "email": body.email,
            "phone": body.phone,
            "stance": body.stance,
            "topic_note": body.topic_note.strip(),
            "queue_order": next_ord,
            "status": "waiting",
            "client_key": client,
        })
        cancel_token = secrets.token_urlsafe(32)
        speaker_queries.save_cancel_token(conn, speaker_id, _hash_token(cancel_token))
        held = _confirm_to_speaker(conn, agenda_id, body.email, cancel_token)
        full = speaker_queries.saved_speaker(conn, speaker_id)
        if may_email_staff(conn, request, "agendas_speaker_signup"):
            send_notification_email(
                "agendas_speaker_signup",
                f"New Speaker Sign-up: {name}",
                f"Agenda #{agenda_id}\nSpeaker: {name}\nStance: {words_for('speaker_stance', body.stance)}\nTopic: {body.topic_note.strip() or 'General'}",
                link_path=f"/app#agendas/{agenda_id}/live",
                conn=conn,
                actor="",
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
    """Confirm the sign-up, with the way to take it back. True when the limit for one address held the message back."""
    base = email_base_url()
    meeting = meeting_queries.title_and_time(conn, agenda_id)
    when = ", ".join(part for part in (in_words(meeting["meeting_date"]), clock_in_words(meeting["meeting_time"])) if part)
    cancel = f"\n\nIf you will not speak, open this link and press Cancel My Sign-Up: {base}{_cancel_path(token)}" if base else ""
    return send_receipt(
        conn,
        email,
        "You are signed up to speak",
        f"You are signed up to speak at {meeting['title']}{f' on {when}' if when else ''}. "
        f"Come to the meeting and wait to be called.{cancel}",
        purpose="speaker",
    )


def _nothing_to_cancel():
    return email_link_page(
        "Nothing to Cancel",
        "This sign-up was already cancelled, or the speaker has been called. Contact the clerk if this is wrong.",
        status_code=404,
    )


@router.get("/public/speaker-signups/cancel", response_class=HTMLResponse)
def cancel_signup_page(token: str = Query("", max_length=128)):
    with pool.connection() as conn:
        found = speaker_queries.waiting_signup(conn, _hash_token(token))
    if not found:
        return _nothing_to_cancel()
    return email_link_page(
        "Cancel Speaker Sign-Up",
        f"Cancel your sign-up to speak at {found['title']}?",
        action=_cancel_path(token),
        button="Cancel My Sign-Up",
    )


@router.post("/public/speaker-signups/cancel", response_class=HTMLResponse)
def cancel_signup(token: str = Query("", max_length=128)):
    require_not_demo_mode("Cancelling a speaker sign-up")
    with pool.connection() as conn, conn.transaction():
        found = speaker_queries.lock_waiting_signup(conn, _hash_token(token))
        if found:
            speaker_queries.mark_cancelled(conn, found["id"])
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
            raise NotFound("Agenda not found")
        ag = meeting_queries.agenda_on_board(conn, agenda_id)
        if not ag:
            raise NotFound("Agenda not found")

        item_rows = meeting_queries.items_on_board(conn, agenda_id)
        speaker_rows = speaker_queries.speakers_now_or_next(conn, agenda_id)
        # Recorded votes are draft minutes: public only while the board is broadcasting or once approved.
        show_votes = bool(ag["live_board_active"]) or ag["minutes_status"] == "approved"
        motions = motion_queries.motions_of(conn, [r["id"] for r in item_rows]) if show_votes else {}
        items = with_public_names(
            conn, [{**dict(zip(r.keys(), r, strict=True)), "motions": motions.get(r["id"], [])} for r in item_rows],
        ) if show_votes else item_rows

    items_summary = []
    active_item = None
    live_item_id = ag["live_item_id"]
    for item_row in items:
        r: Row | dict = item_row
        if not show_votes:
            shown = ("id", "position", "title", "section", "recommended_motion")
            r = {**{name: r[name] for name in shown}, "minutes_action": "", "minutes_motion_by": "",
                 "minutes_second_by": "", "minutes_vote": "", "minutes_roll_call": [], "motions": []}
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
            "motions": r["motions"],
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


@router.get("/{agenda_id}/speakers", response_model=list[AgendaSpeakerOut], response_model_exclude_unset=True)
def list_staff_speakers(agenda_id: int, _: dict = Depends(get_agenda_manager)):
    with pool.connection() as conn:
        rows = speaker_queries.speakers(conn, agenda_id)
    return [_row_to_speaker(r, include_contact=True) for r in rows]


@router.post(
    "/{agenda_id}/speakers", status_code=201, response_model=AgendaSpeakerOut, response_model_exclude_unset=True,
)
def add_staff_speaker(agenda_id: int, body: StaffSpeakerIn, user: dict = Depends(get_agenda_manager)):
    name = " ".join(body.speaker_name.split())
    with pool.connection() as conn, conn.transaction():
        if not meeting_queries.agenda_exists(conn, agenda_id):
            raise NotFound("Agenda not found")
        if body.agenda_item_id is not None and not meeting_queries.item_is_on_agenda(conn, agenda_id, body.agenda_item_id):
            raise Refusal("Selected agenda item does not belong to this agenda")
        next_ord = speaker_queries.next_queue_order(conn, agenda_id)
        speaker_id = speaker_queries.insert_speaker(conn, {
            "agenda_id": agenda_id,
            "agenda_item_id": body.agenda_item_id,
            "speaker_name": name,
            "organization": body.organization.strip(),
            "email": body.email,
            "phone": body.phone,
            "stance": body.stance,
            "topic_note": body.topic_note.strip(),
            "queue_order": next_ord,
            "speaking_seconds": body.speaking_seconds,
            "status": "waiting",
        })
        full = speaker_queries.saved_speaker(conn, speaker_id)
        record_audit(user["username"], "agenda.speaker_add", "agendas", str(agenda_id), f"Added speaker {name} to agenda #{agenda_id}", conn=conn)
    return _row_to_speaker(full, include_contact=True)


@router.patch("/{agenda_id}/speakers/{speaker_id}", response_model=AgendaSpeakerOut, response_model_exclude_unset=True)
def update_staff_speaker(
    agenda_id: int,
    speaker_id: int,
    body: SpeakerPatch,
    user: dict = Depends(get_agenda_manager),
):
    with pool.connection() as conn, conn.transaction():
        # Ensure only one speaker is 'speaking' at a time
        if body.status == "speaking":
            speaker_queries.finish_other_speakers(conn, agenda_id, speaker_id)
        if not speaker_queries.change_speaker(
            conn, agenda_id, speaker_id,
            status=body.status, queue_order=body.queue_order, speaking_seconds=body.speaking_seconds,
        ):
            raise NotFound("Speaker not found")
        full = speaker_queries.saved_speaker(conn, speaker_id)
        record_audit(user["username"], "agenda.speaker_update", "agendas", str(agenda_id), f"Updated speaker #{speaker_id} ({in_sentence('speaker_status', body.status) if body.status else 'edit'})", conn=conn)
    return _row_to_speaker(full, include_contact=True)


@router.delete("/{agenda_id}/speakers/{speaker_id}", response_model=DeletedOut, response_model_exclude_unset=True)
def delete_staff_speaker(agenda_id: int, speaker_id: int, user: dict = Depends(get_agenda_manager)):
    require_not_demo_mode("Deleting agenda speakers")
    with pool.connection() as conn:
        row = speaker_queries.delete_speaker(conn, agenda_id, speaker_id)
        if not row:
            raise NotFound("Speaker not found")
        ask_to_delete(f"the speaker {row['speaker_name']}")
        record_audit(user["username"], "agenda.speaker_delete", "agendas", str(agenda_id), f"Removed speaker #{speaker_id}", conn=conn)
    return {"deleted": True, "id": speaker_id}


@router.patch("/{agenda_id}/live-board", response_model=StaffLiveBoardOut, response_model_exclude_unset=True)
def update_live_board(
    agenda_id: int,
    body: LiveBoardPatch,
    user: dict = Depends(get_agenda_manager),
):
    """Set the active agenda item and broadcast status for the Live Electronic Voting Board."""
    with pool.connection() as conn:
        if body.live_item_id is not None and not meeting_queries.item_is_on_agenda(conn, agenda_id, body.live_item_id):
            raise Refusal("Item does not belong to this agenda")
        row = meeting_queries.change_live_board(
            conn, agenda_id,
            set_item="live_item_id" in body.model_fields_set, item_id=body.live_item_id, active=body.live_board_active,
        )
        if not row:
            raise NotFound("Agenda not found")
        record_audit(user["username"], "agenda.live_board", "agendas", str(agenda_id), f"Updated live board for agenda #{agenda_id}", conn=conn)
    return {"agenda_id": row["id"], "live_item_id": row["live_item_id"], "live_board_active": bool(row["live_board_active"])}
