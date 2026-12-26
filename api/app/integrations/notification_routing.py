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

"""Who is told about what, by email and under the staff bell."""
import re

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from ..audit import record_audit
from ..auth.config import require_not_demo_mode
from ..auth.roles import effective_permissions, has_permission
from ..auth.sessions import require_permission
from ..db import pool
from ..mail import load_notification_routing
from ..registry import modules_shown
from ..rows import Conn, Row
from .email_lists import parse_and_validate_email_list


router = APIRouter()


# Staff also choose who hears about late work (sla.py), which is not a module.
_SHARED_ALERT_GROUPS = ("sla",)


def _alert_groups() -> dict[str, str]:
    """Each group of events, with the permission to choose who is told."""
    return {
        **{group: f"{group}.manage" for group in _SHARED_ALERT_GROUPS},
        **{g: m.alerts.chosen_with.get(g, f"{g}.manage") for m in modules_shown() for g in m.alerts.groups},
    }


def _require_alert_manager(request: Request) -> dict:
    """Someone who may choose who is told about at least one group of events."""
    return require_permission("settings.manage", *_alert_groups().values())(request)


_MAX_NOTIFICATION_USER_IDS = 50


class NotificationRuleIn(BaseModel):
    user_ids: list[int] = Field(default_factory=list, max_length=_MAX_NOTIFICATION_USER_IDS)
    extra_emails: str = Field("", max_length=2000)
    email_enabled: bool = True
    gavel_enabled: bool = True


class ModuleNotificationsIn(BaseModel):
    rules: dict[str, NotificationRuleIn] = Field(default_factory=dict, max_length=100)


def _working_permissions(group: str) -> set[str]:
    """The permissions for the work that a group of events is about. Whoever has one can open what an alert links to."""
    if group in _SHARED_ALERT_GROUPS:
        return {"settings.manage", *(rule.permission for m in modules_shown() for rule in m.alerts.deadlines)}
    return {f"{group}.manage", *(
        permission for m in modules_shown() for event, permission in m.alerts.everyone_unless_chosen.items()
        if event.startswith(f"{group}_")
    )}


def _staff_who_may_be_told(conn: Conn, group: str) -> list[Row]:
    needed = _working_permissions(group)
    rows = conn.execute(
        "SELECT id, username, role, permissions, email <> '' AS has_email FROM users "
        "WHERE is_active = TRUE AND role NOT IN ('applicant', 'read_only') ORDER BY username"
    ).fetchall()
    return [
        r for r in rows
        if any(has_permission({"permissions": effective_permissions(r["role"], r["permissions"])}, p) for p in needed)
    ]


@router.get("/notification-users")
def list_notification_users(module_id: str = Query(max_length=64), user: dict = Depends(_require_alert_manager)):
    """The active staff who can be chosen for a group of events, without their addresses."""
    _require_module_pref_access(module_id, user)
    with pool.connection() as conn:
        rows = _staff_who_may_be_told(conn, module_id)
    return [{"id": r["id"], "username": r["username"], "has_email": r["has_email"]} for r in rows]


def _require_module_pref_access(module_id: str, user: dict) -> None:
    needed = _alert_groups().get(module_id)
    if needed is None:
        raise HTTPException(status_code=404, detail="Unknown notification module")
    if not (has_permission(user, "settings.manage") or has_permission(user, needed)):
        raise HTTPException(status_code=403, detail="Insufficient permissions")


@router.get("/notifications/{module_id}")
def get_module_notifications(
    module_id: str,
    user: dict = Depends(_require_alert_manager),
):
    _require_module_pref_access(module_id, user)
    prefix = f"{module_id}_"
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT config FROM core_integrations WHERE provider = 'email_routing'"
        ).fetchone()
    all_rules = row[0] if (row and isinstance(row[0], dict)) else {}
    mod_rules = {
        k: {
            "user_ids": list(v.get("user_ids") or []),
            "extra_emails": v.get("extra_emails") or "",
            "email_enabled": v.get("email_enabled") is not False,
            "gavel_enabled": v.get("gavel_enabled") is not False,
        }
        for k, v in all_rules.items()
        if k.startswith(prefix) and isinstance(v, dict)
    }
    return {"module_id": module_id, "rules": mod_rules}


@router.put("/notifications/{module_id}")
def update_module_notifications(
    module_id: str,
    body: ModuleNotificationsIn,
    user: dict = Depends(_require_alert_manager),
):
    require_not_demo_mode("Modifying notification routing")
    _require_module_pref_access(module_id, user)
    prefix = f"{module_id}_"
    _EV_KEY_RE = re.compile(r"^[a-z0-9_]{1,64}$")
    validated_rules: dict[str, dict] = {}
    for ev_key, rule in body.rules.items():
        if not ev_key.startswith(prefix):
            continue
        if not _EV_KEY_RE.match(ev_key):
            raise HTTPException(status_code=400, detail="Invalid notification event key")
        clean_extra = parse_and_validate_email_list(rule.extra_emails, field_label="Extra notification emails")
        validated_rules[ev_key] = {
            "user_ids": sorted({int(uid) for uid in rule.user_ids})[:_MAX_NOTIFICATION_USER_IDS],
            "extra_emails": ", ".join(clean_extra),
            "email_enabled": bool(rule.email_enabled),
            "gavel_enabled": bool(rule.gavel_enabled),
        }
    all_uids = sorted({uid for r in validated_rules.values() for uid in r["user_ids"]})
    with pool.connection() as conn, conn.transaction():
        saved = load_notification_routing(conn)
        already_saved = {
            uid for k, r in saved.items() if k.startswith(prefix) and isinstance(r, dict)
            for uid in (r.get("user_ids") or [])
        }
        if all_uids:
            valid_uids = {r["id"] for r in _staff_who_may_be_told(conn, module_id)}
            # Someone selected earlier may since have been disabled or lost their access: drop them quietly.
            if set(all_uids) - valid_uids - already_saved:
                raise HTTPException(
                    status_code=400,
                    detail="Notification recipients must be active staff with access to this part of the site",
                )
            for r in validated_rules.values():
                r["user_ids"] = [uid for uid in r["user_ids"] if uid in valid_uids]
        conn.execute(
            "INSERT INTO core_integrations (provider, enabled, config, updated_by, updated_at) "
            "VALUES ('email_routing', TRUE, '{}'::jsonb, %s, now()) "
            "ON CONFLICT (provider) DO NOTHING",
            (user["username"],),
        )
        row = conn.execute(
            "SELECT config FROM core_integrations WHERE provider = 'email_routing' FOR UPDATE"
        ).fetchone()
        all_rules = dict(row[0]) if (row and isinstance(row[0], dict)) else {}
        for k in list(all_rules.keys()):
            if k.startswith(prefix):
                del all_rules[k]
        all_rules.update(validated_rules)
        conn.execute(
            """
            UPDATE core_integrations
            SET config = %s, updated_by = %s, updated_at = now()
            WHERE provider = 'email_routing'
            """,
            (Jsonb(all_rules), user["username"]),
        )
    record_audit(
        user["username"],
        "integrations.notifications_updated",
        "core_integrations",
        module_id,
        f"Updated notification routing for {module_id}",
    )
    return get_module_notifications(module_id, user)
