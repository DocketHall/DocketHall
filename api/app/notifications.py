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

from datetime import UTC, datetime
from functools import partial
import re
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from .auth import sessions as auth_sessions, roles as auth_roles
from . import mail, outbox, residency
from .backup.offsite import offsite_failure_items
from .db import pool
from .module_answers import answer_of
from .notification_items import MOST_OF_A_KIND, ActionItem, Bell, snippet, table_exists
from .payments.notifications import card_refund_items, payment_reversal_items, stripe_key_items, unapplied_payment_items
from .pdf_accessibility.companions import stale_companion_items
from .pdf_accessibility.remediation_requests import remediation_request_items
from .registry import get_all_registered_modules, get_enabled_modules
from .rows import Conn, Cursor
from .ask_first import ask_first

router = APIRouter(prefix="/api/notifications", tags=["notifications"])

TABLES = """
CREATE TABLE user_notification_resolutions (
    user_id     BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    item_key    TEXT NOT NULL,
    resolved_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, item_key)
);
"""


class ResolveOneIn(BaseModel):
    item_key: str = Field(..., max_length=120)


# As many as one person's list remembers
_MAX_USER_RESOLUTIONS = 1000


class ResolveManyIn(BaseModel):
    item_keys: list[Annotated[str, Field(max_length=120)]] = Field(default_factory=list, max_length=_MAX_USER_RESOLUTIONS)


def _require_user(request: Request) -> dict:
    user = auth_sessions.current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return user


@router.get("/mail-status")
def mail_status(_: dict = Depends(auth_sessions.require_authenticated)) -> dict[str, bool]:
    """Whether outgoing email is set up, and has an address for its links, so that a screen can say so beforehand."""
    with pool.connection() as conn:
        return {"configured": mail.is_set_up(conn), "has_site_address": bool(mail.email_base_url())}


def _payment_items(bell: Bell) -> list[ActionItem]:
    """Card payments that staff have something to do about."""
    if bell.is_resident or not table_exists(bell.cur, "unapplied_payments"):
        return []
    items = [
        *unapplied_payment_items(bell),
        *payment_reversal_items(bell),
        *card_refund_items(bell),
    ]
    if (bell.user.get("role") or "") == "admin":  # only an administrator can change the Stripe settings
        items += stripe_key_items(bell)
    return items


def _accessibility_items(bell: Bell) -> list[ActionItem]:
    """Stale accessible companions and open accessibility requests."""
    if not (auth_roles.has_permission(bell.user, "settings.manage") or auth_roles.has_permission(bell.user, "agendas.manage")):
        return []
    items: list[ActionItem] = []
    if table_exists(bell.cur, "accessible_html_companions"):
        items += stale_companion_items(bell)
    if table_exists(bell.cur, "pdf_remediation_requests"):
        items += remediation_request_items(bell)
    return items


def _backup_items(bell: Bell) -> list[ActionItem]:
    """A failing offsite backup, for those who can open the backup screen's settings."""
    return offsite_failure_items(bell.cur.connection) if auth_sessions.can_manage_infra(bell.user) else []


def _mail_items(bell: Bell) -> list[ActionItem]:
    """Emails that go out without links, or not at all, for administrators."""
    if (bell.user.get("role") or "") != "admin":
        return []
    items: list[ActionItem] = []
    if not mail.email_base_url():
        now = datetime.now(UTC)
        items.append({
            # A new item each day, so that resolving it does not hide it while the address is still missing.
            "key": f"mail-address-{now.date().isoformat()}",
            "category": "mail",
            "badge": "Email links missing",
            "severity": "urgent",
            "title": "The website address is not set",
            "detail": "Emails go out without links, and password resets cannot be sent. Set APP_BASE_URL on the server.",
            "route": "#help/set-up-outgoing-email",
            "created_at": now.isoformat(),
        })
    failed = outbox.failed_emails(bell.cur.connection)
    if failed:
        items.append({
            # Named for the latest, so that resolving it does not hide the next failure.
            "key": f"mail-failed-{failed['latest_id']}",
            "category": "mail",
            "badge": "Email not sent",
            "severity": "urgent",
            "title": f"{failed['count']} email{'' if failed['count'] == 1 else 's'} could not be sent",
            "detail": failed["last_error"],
            "route": "#integrations",
            "created_at": failed["created_at"].isoformat(),
        })
    return items


def _residency_items(bell: Bell) -> list[ActionItem]:
    """Residents waiting for their address to be verified."""
    if not auth_roles.has_permission(bell.user, "residents.verify"):
        return []
    return [
        {
            "key": f"residency-{row['id']}",
            "category": "residency",
            "badge": "Address to verify",
            "severity": "standard",
            "title": snippet(row["address_text"], 64),
            "detail": "A resident asked the city to verify this address.",
            "route": "#resident-addresses",
            "created_at": row["requested_at"].isoformat(),
        }
        for row in bell.no_more_than_most(residency.requests_waiting(bell.cur.connection, MOST_OF_A_KIND + 1, 0))
    ]


def pending_action_items(conn: Conn, user: dict) -> tuple[list[ActionItem], bool]:
    """Everything that waits for this person, urgent first and then newest first, and whether there is more.

    The page, the bell and the assistant all read this, so that they give the same number.
    """
    uid = int(user["id"])
    is_resident = (user.get("role") or "").strip() in ("applicant", "read_only")
    routing = mail.load_notification_routing(conn)
    failed: list[str] = []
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

        def shows(event: str, permission: str) -> bool:
            return mail.should_show_gavel_event(routing, event, uid, auth_roles.has_permission(user, permission))

        bell = Bell(cur, user, user_title, is_resident, shows)
        items = _payment_items(bell) + _accessibility_items(bell) + _residency_items(bell) + _backup_items(bell) + _mail_items(bell)
        for module in get_enabled_modules():
            if module.alerts.bell:
                items += answer_of(conn, module.id, "action items", partial(module.alerts.bell.waiting, bell), [], failed)

    visible = [it for it in items if it["key"] not in resolved_keys]
    visible.sort(key=lambda x: x["created_at"], reverse=True)
    visible.sort(key=lambda x: x["severity"] != "urgent")
    return visible, bell.cut_short or bool(failed)


@router.get("/pending")
def list_pending_notifications(request: Request):
    """Return unresolved action items tailored to the signed-in user's role & permissions."""
    user = _require_user(request)
    with pool.connection() as conn:
        items, more = pending_action_items(conn, user)
    return {"items": items, "count": len(items), "at_least": more}


# Of the items above. Each module adds its own.
_SHARED_KEYS = ("pdf-stale-", "pdf-req-", "residency-", "backup-", "payment-", "mail-")
_NOTIFICATION_KEY_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,120}$")


def _is_valid_notification_key(key: str) -> bool:
    of_modules = [
        k for m in get_all_registered_modules() if m.alerts.bell for k in (f"{m.id}-", *m.alerts.bell.keys)
    ]
    return bool(_NOTIFICATION_KEY_RE.fullmatch(key or "") and key.startswith((*_SHARED_KEYS, *of_modules)))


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
    keys = list(dict.fromkeys(str(k).strip() for k in (body.item_keys or []) if str(k).strip()))
    if not keys:
        return {"ok": True, "resolved": 0}
    if any(not _is_valid_notification_key(k) for k in keys):
        raise HTTPException(status_code=400, detail="Invalid item_key in item_keys")
    uid = int(user["id"])
    if uid <= 0 or user.get("is_platform_support"):
        return {"ok": True, "resolved": len(keys)}
    ask_first(
        "resolve_all", f"Resolve {len(keys):,} action {'item' if len(keys) == 1 else 'items'}?", button="Resolve",
        because="They leave your list and cannot be put back there. The records themselves do not change.",
    )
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
