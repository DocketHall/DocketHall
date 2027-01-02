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

"""What an agenda still needs before it can be published, all at once, and when it must be posted.

Publishing checks the same things again and refuses at the first; see ``publishing.finalize_agenda``.
"""
from fastapi import APIRouter, Depends

from ...values.civic_time import city_now, city_today
from ...db import pool
from ...pdf_accessibility import companions as pdf_companions
from ...db.rows import Conn, Row
from ...text.words import counted
from . import ordinance_queries
from .helpers import images_without_description, load_preferences, media_row, media_text_problem
from .ordinance_steps import hearing_notice_problem
from .own_boards import get_agenda_manager
from .publishing import posting_deadline
from .queries import agenda_details
from .services import loaded_agenda
from .staff_answers import AgendaReadinessOut

router = APIRouter()


def _problem(text: str, fix: str, item_id: int | None = None) -> dict:
    """`fix` says where it is put right: "date", "recording" or "item"."""
    return {"text": text, "fix": fix, "item_id": item_id}


def _attached_pdfs(agenda: dict) -> list[tuple[dict, dict]]:
    """Each attached PDF with its item. An uploaded packet is shown instead of them."""
    if agenda["has_uploaded_packet"]:
        return []
    return [(item, doc) for item in agenda["items"] for doc in item["documents"] if doc["doc_type"] == "PDF"]


def _problems(conn: Conn, agenda: dict) -> list[dict]:
    found = [] if agenda["meeting_date"] else [_problem("Set the meeting date.", "date")]
    found += [
        _problem(f"Item {r['position']}: describe the picture “{r['title']}”.", "item", r["item_id"])
        for r in images_without_description(conn, agenda["id"])
    ]
    if recording := media_text_problem(*media_row(conn, agenda["id"])):
        found.append(_problem(recording, "recording"))
    if pdf_companions.get_pdf_settings_row(conn)["publish_policy"] == "strict":
        found += [
            _problem(f"Item {item['position']}: “{doc['title']}” does not pass the accessibility checks.", "item", item["id"])
            for item, doc in _attached_pdfs(agenda) if doc["needs_accessibility_fix"]
        ]
    return found


def _hearing_notes(conn: Conn, agenda: dict, stored: Row, notice_days: int) -> list[str]:
    """Ordinances on the agenda whose hearing that day was not announced in time."""
    places = {it["ordinance_number"].strip().lower(): it["position"] for it in agenda["items"] if it["ordinance_number"].strip()}
    return [
        f"Item {places[o['number'].lower()]}: {problem}"
        for o in ordinance_queries.heard_on(conn, stored["meeting_date"], list(places))
        if (problem := hearing_notice_problem(o["hearing_on"], o["hearing_notice_on"], notice_days, city_today(conn)))
    ]


def _notes(agenda: dict) -> list[str]:
    """Worth a look, but no reason not to publish."""
    if agenda["has_uploaded_packet"]:
        return []
    if not agenda["items"]:
        return ["This agenda has no items yet."]
    bare = sum(1 for item in agenda["items"] if not item["section"].strip())
    return [f"{counted(bare, 'item')} {'has' if bare == 1 else 'have'} no section."] if bare else []


@router.get("/{agenda_id}/readiness", response_model=AgendaReadinessOut, response_model_exclude_unset=True)
def get_readiness(agenda_id: int, _: dict = Depends(get_agenda_manager)):
    with pool.connection() as conn:
        agenda = loaded_agenda(conn, agenda_id)
        stored = agenda_details(conn, agenda_id)
        settings = load_preferences(conn)
        deadline = posting_deadline(conn, settings, stored["meeting_date"], stored["meeting_time"]) if stored else None
        return {
            "problems": _problems(conn, agenda),
            "notes": _notes(agenda) + (_hearing_notes(conn, agenda, stored, settings["hearing_notice_days"]) if stored else []),
            "post_by": deadline.isoformat() if deadline else None,
            "late": bool(deadline and city_now(conn) > deadline),
            "notice_hours": settings["posting_notice_hours"],
        }
