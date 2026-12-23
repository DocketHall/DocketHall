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

"""Role-aware pending action items & notification resolution endpoints."""
from __future__ import annotations

import re
from typing import Annotated, NamedTuple

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from .auth import sessions as auth_sessions, roles as auth_roles
from . import mail
from .agendas.notifications import council_proposal_items, public_comment_items, speaker_items
from .blog.notifications import blog_comment_items
from .city_calendar.routes import reservation_request_items
from .city_calendar.programs import program_registration_items
from .complaints.notifications import complaint_items, work_order_items
from .db import pool
from .forms import form_submission_items
from .notices import notice_response_items
from .notification_items import table_exists
from .payments.notifications import contested_citation_items, unapplied_payment_items
from .pdf_accessibility.companions import remediation_request_items, stale_companion_items
from .permits.notifications import (
    as_built_items,
    permit_feedback_items,
    resident_permit_items,
    routed_step_items,
    submitted_permit_items,
)
from .records import foia_request_items
from .registry import get_all_registered_modules, get_enabled_module_ids, get_enabled_modules, is_feature_enabled
from .locks import AdvisoryLock
from . import migrations
from .rows import Cursor

router = APIRouter(prefix="/api/notifications", tags=["notifications"])

SCHEMA = """
CREATE TABLE IF NOT EXISTS user_notification_resolutions (
    user_id     BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    item_key    TEXT NOT NULL,
    resolved_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, item_key)
);
"""


def bootstrap() -> None:
    with pool.connection() as conn, conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (AdvisoryLock.NOTIFICATIONS_SCHEMA,))
        migrations.run_baseline(conn, SCHEMA)


class ResolveOneIn(BaseModel):
    item_key: str = Field(..., max_length=120)


class ResolveManyIn(BaseModel):
    item_keys: list[Annotated[str, Field(max_length=120)]] = Field(default_factory=list, max_length=200)


def _require_user(request: Request) -> dict:
    user = auth_sessions.current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return user


class _Bell(NamedTuple):
    """What each section needs to know about the person looking."""

    cur: Cursor
    user: dict
    uid: int
    username: str
    user_title: str
    is_resident: bool
    enabled: set[str]
    routing: dict

    def gavel(self, event: str, permission: str) -> bool:
        """Whether the city's alert routing shows this kind of event to this person."""
        return mail.should_show_gavel_event(
            self.routing, event, self.uid, auth_roles.has_permission(self.user, permission)
        )


def _permit_items(ctx: _Bell) -> list[dict]:
    """Sections 1 to 3: a person's own permits, steps routed to them, and the clerk queue."""
    if "permits" not in ctx.enabled or not table_exists(ctx.cur, "permits"):
        return []
    can_manage = auth_roles.has_permission(ctx.user, "permits.manage")
    has_messages = table_exists(ctx.cur, "permit_messages")
    items: list[dict] = []
    if ctx.is_resident or not can_manage:
        items += resident_permit_items(ctx.cur, ctx.uid, ctx.username, has_messages)
    if ctx.is_resident:
        return items
    if can_manage and table_exists(ctx.cur, "permit_workflow_steps"):
        items += routed_step_items(ctx.cur, ctx.username, ctx.user_title)
    if ctx.gavel("permits_submitted", "permits.manage"):
        items += submitted_permit_items(ctx.cur)
    if ctx.gavel("permits_updated", "permits.manage"):
        items += as_built_items(ctx.cur)
        if has_messages:
            items += permit_feedback_items(ctx.cur, ctx.username)
    return items


def _agenda_items(ctx: _Bell) -> list[dict]:
    """Section 4: proposals, public comments and speaker sign-ups."""
    if "agendas" not in ctx.enabled or ctx.is_resident:
        return []
    items: list[dict] = []
    if (
        table_exists(ctx.cur, "council_submissions")
        and is_feature_enabled("agendas", "council_submissions")
        and ctx.gavel("agendas_council_submission", "agendas.manage")
    ):
        items += council_proposal_items(ctx.cur)
    if table_exists(ctx.cur, "agenda_public_comments") and ctx.gavel("agendas_public_comment", "agendas.manage"):
        items += public_comment_items(ctx.cur)
    if table_exists(ctx.cur, "agenda_speakers") and ctx.gavel("agendas_speaker_signup", "agendas.manage"):
        items += speaker_items(ctx.cur)
    return items


def _complaint_items(ctx: _Bell) -> list[dict]:
    """Section 5: complaints and public works orders."""
    if "complaints" not in ctx.enabled or ctx.is_resident:
        return []
    items: list[dict] = []
    if table_exists(ctx.cur, "complaints") and ctx.gavel("complaints_submitted", "complaints.manage"):
        items += complaint_items(ctx.cur, auth_roles.has_permission(ctx.user, "complaints.view_private"))
    if (
        table_exists(ctx.cur, "public_works_orders")
        and is_feature_enabled("complaints", "work_orders")
        and ctx.gavel("complaints_work_order", "complaints.manage")
    ):
        items += work_order_items(ctx.cur)
    return items


def _calendar_items(ctx: _Bell) -> list[dict]:
    """Section 6: facility reservations and program registrations."""
    if "reservations" not in ctx.enabled or ctx.is_resident:
        return []
    items: list[dict] = []
    if (
        table_exists(ctx.cur, "facility_reservations")
        and is_feature_enabled("reservations", "reservations")
        and ctx.gavel("calendar_reservation_requested", "calendar.manage")
    ):
        items += reservation_request_items(ctx.cur)
    if table_exists(ctx.cur, "program_registrations") and ctx.gavel("calendar_program_registration", "calendar.manage"):
        items += program_registration_items(ctx.cur)
    return items


def _record_items(ctx: _Bell) -> list[dict]:
    """Section 7: records requests."""
    if (
        "records" in ctx.enabled
        and not ctx.is_resident
        and table_exists(ctx.cur, "public_records_requests")
        and is_feature_enabled("records", "foia_requests")
        and ctx.gavel("records_foia", "records.manage")
    ):
        return foia_request_items(ctx.cur)
    return []


def _communication_items(ctx: _Bell) -> list[dict]:
    """Sections 8 to 10: form submissions, blog comments and notice responses."""
    if "communications" not in ctx.enabled or ctx.is_resident:
        return []
    items: list[dict] = []
    if table_exists(ctx.cur, "city_form_submissions") and ctx.gavel("forms_submitted", "forms.manage"):
        items += form_submission_items(ctx.cur)
    if table_exists(ctx.cur, "blog_comments") and ctx.gavel("blog_comment_pending", "blog.manage"):
        items += blog_comment_items(ctx.cur)
    if table_exists(ctx.cur, "city_notice_responses") and ctx.gavel("notices_responses", "notices.manage"):
        items += notice_response_items(ctx.cur)
    return items


def _billing_items(ctx: _Bell) -> list[dict]:
    """Sections 11 and 12: contested citations and payments that could not be credited."""
    if ctx.is_resident:
        return []
    items: list[dict] = []
    if (
        "citations" in ctx.enabled
        and table_exists(ctx.cur, "municipal_bills")
        and ctx.gavel("citations_contested", "citations.manage")
    ):
        items += contested_citation_items(ctx.cur)
    if table_exists(ctx.cur, "unapplied_payments"):
        items += unapplied_payment_items(ctx.cur, ctx.user)
    return items


def _accessibility_items(ctx: _Bell) -> list[dict]:
    """Stale accessible companions and open accessibility requests."""
    if not (auth_roles.has_permission(ctx.user, "settings.manage") or auth_roles.has_permission(ctx.user, "agendas.manage")):
        return []
    items: list[dict] = []
    if table_exists(ctx.cur, "accessible_html_companions"):
        items += stale_companion_items(ctx.cur)
    if table_exists(ctx.cur, "pdf_remediation_requests"):
        items += remediation_request_items(ctx.cur)
    return items


_SECTIONS = (
    _permit_items,
    _agenda_items,
    _complaint_items,
    _calendar_items,
    _record_items,
    _communication_items,
    _billing_items,
    _accessibility_items,
)


@router.get("/pending")
def list_pending_notifications(request: Request):
    """Return unresolved action items tailored to the signed-in user's role & permissions."""
    user = _require_user(request)
    uid = int(user["id"])
    username = (user.get("username") or "").strip()
    is_resident = (user.get("role") or "").strip() in ("applicant", "read_only")
    enabled = set(get_enabled_module_ids())

    with pool.connection() as conn:
        routing = mail.load_notification_routing(conn)
        with conn.cursor() as cur:
            cur.execute(
                "SELECT item_key FROM user_notification_resolutions "
                "WHERE user_id = %s AND resolved_at >= now() - interval '90 days' "
                "ORDER BY resolved_at DESC, item_key DESC LIMIT %s",
                (uid, _MAX_USER_RESOLUTIONS),
            )
            resolved_keys = {r[0] for r in cur.fetchall()}

            cur.execute("SELECT title FROM users WHERE id = %s", (uid,))
            title_row = cur.fetchone()
            user_title = (title_row[0] if title_row else "") or ""
            ctx = _Bell(cur, user, uid, username, user_title, is_resident, enabled, routing)
            items = [item for section in _SECTIONS for item in section(ctx)]
            for module in get_enabled_modules():
                if module.action_items:
                    items += module.action_items(cur, user)

    visible = [it for it in items if it["key"] not in resolved_keys]
    visible.sort(key=lambda x: (0 if x["severity"] == "urgent" else 1, x["created_at"]), reverse=False)
    # Sort urgent first, then newest first within each severity
    visible.sort(key=lambda x: x["created_at"], reverse=True)
    visible.sort(key=lambda x: 0 if x["severity"] == "urgent" else 1)
    return {"items": visible, "count": len(visible)}


_MAX_USER_RESOLUTIONS = 1000
_VALID_NOTIFICATION_KEY_PREFIXES = (
    "permit-pay-",
    "permit-info-",
    "permit-status-",
    "permit-res-msg-",
    "permit-step-",
    "permit-submitted-",
    "permit-as-built-",
    "permit-msg-",
    "agenda-proposal-",
    "agenda-comment-",
    "agenda-speaker-",
    "complaint-",
    "work-order-",
    "reservation-",
    "program-reg-",
    "foia-",
    "form-sub-",
    "blog-comment-",
    "notice-resp-",
    "citation-contested-",
    "pdf-stale-",
    "pdf-req-",
)
_NOTIFICATION_KEY_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,120}$")


def _is_valid_notification_key(key: str) -> bool:
    prefixes = _VALID_NOTIFICATION_KEY_PREFIXES + tuple(f"{m.id}-" for m in get_all_registered_modules() if m.action_items)
    return bool(_NOTIFICATION_KEY_RE.fullmatch(key or "") and key.startswith(prefixes))


def _prune_user_resolutions(cur: Cursor, uid: int) -> None:
    cur.execute(
        "DELETE FROM user_notification_resolutions "
        "WHERE user_id = %s AND ("
        "  resolved_at < now() - interval '90 days' "
        "  OR item_key NOT IN ("
        "    SELECT item_key FROM user_notification_resolutions "
        "    WHERE user_id = %s ORDER BY resolved_at DESC, item_key DESC LIMIT %s"
        "  )"
        ")",
        (uid, uid, _MAX_USER_RESOLUTIONS),
    )


@router.post("/resolve")
def resolve_notification(body: ResolveOneIn, request: Request):
    """Mark a single notification item key as resolved for the current user."""
    user = _require_user(request)
    key = (body.item_key or "").strip()
    if not _is_valid_notification_key(key):
        raise HTTPException(status_code=400, detail="Valid item_key is required")
    uid = int(user["id"])
    if uid <= 0 or user.get("is_platform_support"):
        return {"ok": True, "item_key": key}
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO user_notification_resolutions (user_id, item_key)
                VALUES (%s, %s)
                ON CONFLICT (user_id, item_key) DO UPDATE SET resolved_at = now()
                """,
                (uid, key),
            )
            _prune_user_resolutions(cur, uid)
        conn.commit()
    return {"ok": True, "item_key": key}


@router.post("/resolve-all")
def resolve_all_notifications(body: ResolveManyIn, request: Request):
    """Mark multiple notification item keys as resolved for the current user."""
    user = _require_user(request)
    # The request model refuses more than 200 keys, so everything accepted is processed.
    keys = list(dict.fromkeys(str(k).strip() for k in (body.item_keys or []) if str(k).strip()))
    if not keys:
        return {"ok": True, "resolved": 0}
    if any(not _is_valid_notification_key(k) for k in keys):
        raise HTTPException(status_code=400, detail="Invalid item_key in item_keys")
    uid = int(user["id"])
    if uid <= 0 or user.get("is_platform_support"):
        return {"ok": True, "resolved": len(keys)}
    with pool.connection() as conn:
        with conn.cursor() as cur:
            for key in keys:
                cur.execute(
                    """
                    INSERT INTO user_notification_resolutions (user_id, item_key)
                    VALUES (%s, %s)
                    ON CONFLICT (user_id, item_key) DO UPDATE SET resolved_at = now()
                    """,
                    (uid, key),
                )
            _prune_user_resolutions(cur, uid)
        conn.commit()
    return {"ok": True, "resolved": len(keys)}
