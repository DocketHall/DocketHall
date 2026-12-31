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

"""Deadline rules a city can change, the list of what is late, and the daily email about it.

Each module supplies its rules and its unfinished work (``Alerts.deadlines``).
"""
import logging
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

from .values.dates import in_words
from .audit import record_audit, record_event
from .auth.sessions import current_user, require_permission
from .auth.roles import has_permission
from .auth.config import is_demo_mode, require_not_demo_mode
from .values.civic_time import city_timezone, city_today
from .db import pool
from .values.email_addresses import normalize_forward_emails, parse_and_validate_forward_emails
from .messages.mail import is_set_up, resolve_event_recipients, send_direct_email, send_notification_email
from .registry.module_parts import DeadlineRule
from .registry import get_all_registered_modules, is_feature_enabled, is_module_enabled, modules_shown
from .db.request_memory import forget
from . import tenancy
from .limits import rate_limit
from .db.rows import Conn, returned_row
from .saving.ask_first import ask_first, counted
from .values.field_errors import field_error
from .saving.two_editors import ask_before_overwriting
from .answers import Answer
from .text.words import ListedStatusKind
from typing import Literal

AlertSeverity = Literal["warning", "overdue"]

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/sla", tags=["sla"])

TABLES = """
CREATE TABLE core_sla_rules (
    rule_key         TEXT PRIMARY KEY,
    label            TEXT NOT NULL DEFAULT '',
    module_id        TEXT NOT NULL DEFAULT '',
    target_days      INTEGER NOT NULL DEFAULT 10,
    warning_days     INTEGER NOT NULL DEFAULT 3,
    escalation_email TEXT NOT NULL DEFAULT '',
    auto_escalate    BOOLEAN NOT NULL DEFAULT TRUE,
    enabled          BOOLEAN NOT NULL DEFAULT TRUE,
    updated_by       TEXT NOT NULL DEFAULT '',
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""


class DeadlineRuleOut(Answer):
    rule_key: str
    label: str
    module_id: str
    target_days: int
    warning_days: int
    escalation_email: str
    auto_escalate: bool
    enabled: bool
    updated_by: str
    updated_at: str
    days_set_in: str


class DeadlineRulesOut(Answer):
    rules: list[DeadlineRuleOut]


class DeadlineAlertOut(Answer):
    rule_key: str
    module_id: str
    record_id: int
    reference: str
    title: str
    detail: str
    status: str
    status_kind: ListedStatusKind
    assigned_to: str
    due_date: str
    days_remaining: int
    severity: AlertSeverity
    link_hash: str


class DeadlineCountOut(Answer):
    overdue: int
    warning: int


class DeadlineSummaryOut(Answer):
    total: int
    overdue: int
    warning: int
    by_rule: dict[str, DeadlineCountOut]


class DeadlineAlertsOut(Answer):
    summary: DeadlineSummaryOut
    alerts: list[DeadlineAlertOut]


class DigestRunOut(Answer):
    sent: bool
    recipient_count: int
    overdue_count: int
    warning_count: int
    emailed_rules: list[str]
    summary: list[str]


def add_missing_rules(conn: Conn) -> None:
    """Every rule the modules supply has a row, so that a city can change it."""
    for mod in get_all_registered_modules():
        for rule in mod.alerts.deadlines:
            conn.execute(
                "INSERT INTO core_sla_rules (rule_key, label, module_id, target_days, warning_days) "
                "VALUES (%s, %s, %s, %s, %s) ON CONFLICT (rule_key) DO NOTHING",
                (rule.key, rule.label, mod.id, rule.target_days, rule.warning_days),
            )


def _supplied_rules() -> dict[str, tuple[str, DeadlineRule]]:
    """The rules of the modules this city may be told about (``modules_shown``): key to (module, rule)."""
    return {rule.key: (mod.id, rule) for mod in modules_shown() for rule in mod.alerts.deadlines}


def _row_to_rule(r) -> dict:
    return {
        "rule_key": r["rule_key"],
        "label": r["label"],
        "module_id": r["module_id"],
        "target_days": int(r["target_days"]),
        "warning_days": int(r["warning_days"]),
        "escalation_email": r["escalation_email"] or "",
        "auto_escalate": bool(r["auto_escalate"]),
        "enabled": bool(r["enabled"]),
        "updated_by": r["updated_by"] or "",
        "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
    }


def get_sla_target_days(rule_key: str, default_days: int = 10) -> int:
    try:
        with pool.connection() as conn:
            row = conn.execute(
                "SELECT target_days, enabled FROM core_sla_rules WHERE rule_key = %s",
                (rule_key,),
            ).fetchone()
            if row and row["enabled"] and int(row["target_days"]) > 0:
                return int(row["target_days"])
    except Exception:
        logger.warning("Could not read a service-level rule; using the default", exc_info=True)
    return default_days


def _load_rules_map(conn: Conn) -> dict[str, dict]:
    """The city's saved rules, without any that no module supplies now."""
    supplied = _supplied_rules()
    rows = conn.execute(
        "SELECT rule_key, label, module_id, target_days, warning_days, "
        "escalation_email, auto_escalate, enabled, updated_by, updated_at "
        "FROM core_sla_rules ORDER BY rule_key"
    ).fetchall()
    return {
        r["rule_key"]: {**_row_to_rule(r), "days_set_in": supplied[r["rule_key"]][1].days_set_in}
        for r in rows if r["rule_key"] in supplied
    }


def _alerts_of(conn: Conn, module_id: str, supplied: DeadlineRule, rule: dict, today: date, tz: ZoneInfo) -> list[dict]:
    """What is late under one rule, or will be within its warning days."""

    def last_day(started: datetime) -> date:
        return started.astimezone(tz).date() + timedelta(days=rule["target_days"])

    alerts = []
    for case in supplied.open_cases(conn, last_day):
        days_rem = (case.due - today).days
        if days_rem > rule["warning_days"]:
            continue
        alerts.append({
            "rule_key": supplied.key,
            "module_id": module_id,
            "record_id": case.id,
            "reference": case.reference,
            "title": case.title,
            "detail": case.detail,
            "status": case.status,
            "status_kind": case.status_kind,
            "assigned_to": case.assigned_to,
            "due_date": case.due.isoformat(),
            "days_remaining": days_rem,
            "severity": "overdue" if days_rem < 0 else "warning",
            "link_hash": supplied.link_to(case.id),
        })
    return alerts


def _is_on(module_id: str, rule: DeadlineRule) -> bool:
    return is_feature_enabled(module_id, rule.feature) if rule.feature else is_module_enabled(module_id)


def evaluate_sla_alerts(conn: Conn, allowed_rules: set[str] | None = None) -> dict:
    """What is late, for the rules with these keys or for all. A fault in a module is not hidden: nobody should be
    told that nothing is late when it could not be checked."""
    rules = _load_rules_map(conn)
    today = city_today(conn)
    tz = city_timezone(conn)
    alerts: list[dict] = []
    for key, (module_id, supplied) in _supplied_rules().items():
        rule = rules.get(key)
        if not rule or not rule["enabled"] or (allowed_rules is not None and key not in allowed_rules):
            continue
        if _is_on(module_id, supplied):
            alerts += _alerts_of(conn, module_id, supplied, rule, today, tz)

    alerts.sort(key=lambda a: (0 if a["severity"] == "overdue" else 1, a["days_remaining"], a["reference"]))
    overdue_count = sum(1 for a in alerts if a["severity"] == "overdue")
    warning_count = sum(1 for a in alerts if a["severity"] == "warning")
    by_rule = {}
    for rk, rule in rules.items():
        if not is_module_enabled(rule["module_id"]):
            continue
        if allowed_rules is not None and rk not in allowed_rules:
            continue
        by_rule[rk] = {
            "overdue": sum(1 for a in alerts if a["rule_key"] == rk and a["severity"] == "overdue"),
            "warning": sum(1 for a in alerts if a["rule_key"] == rk and a["severity"] == "warning"),
        }
    return {
        "summary": {
            "total": len(alerts),
            "overdue": overdue_count,
            "warning": warning_count,
            "by_rule": by_rule,
        },
        "alerts": alerts,
    }


def _permitted_rules(user: dict) -> set[str] | None:
    """The keys of the rules this person may see, or None for all of them."""
    if has_permission(user, "settings.manage"):
        return None
    return {key for key, (_, rule) in _supplied_rules().items() if has_permission(user, rule.permission)}


def _require_sla_viewer(request: Request) -> dict:
    user = current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    allowed = _permitted_rules(user)
    if allowed is not None and not allowed:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    return user


class SlaRulePatch(BaseModel):
    target_days: int | None = None
    warning_days: int | None = None
    escalation_email: str | None = Field(default=None, max_length=2000)
    auto_escalate: bool | None = None
    enabled: bool | None = None

    @field_validator("escalation_email")
    @classmethod
    def _validate_escalation_email(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return normalize_forward_emails(v)


@router.get("/rules", response_model=DeadlineRulesOut, response_model_exclude_unset=True)
def list_sla_rules(user: dict = Depends(_require_sla_viewer)):
    allowed_rules = _permitted_rules(user)
    with pool.connection() as conn:
        rules = list(_load_rules_map(conn).values())
    if allowed_rules is not None:
        rules = [
            r for r in rules
            if r["rule_key"] in allowed_rules and is_module_enabled(r["module_id"])
        ]
    return {"rules": rules}


def _require_warning_inside_target(conn: Conn, rule_key: str, body: SlaRulePatch) -> None:
    """A warning that starts before the case does says nothing: every case would have one."""
    if (body.target_days is None and body.warning_days is None) or _supplied_rules()[rule_key][1].days_set_in:
        return
    row = returned_row(conn.execute("SELECT target_days, warning_days FROM core_sla_rules WHERE rule_key = %s FOR UPDATE", (rule_key,)))
    target = row["target_days"] if body.target_days is None else body.target_days
    warning = row["warning_days"] if body.warning_days is None else body.warning_days
    if warning >= target:
        raise field_error(f"Warn fewer days ahead than the target, which is {counted(target, 'day')}", "warning_days")


@router.patch("/rules/{rule_key}", response_model=DeadlineRuleOut, response_model_exclude_unset=True)
def update_sla_rule(
    rule_key: str,
    body: SlaRulePatch,
    user: dict = Depends(require_permission("settings.manage")),
):
    require_not_demo_mode("Updating SLA rules")
    if body.target_days is not None and (body.target_days < 1 or body.target_days > 365):
        raise HTTPException(status_code=400, detail="Target days must be between 1 and 365")
    if body.warning_days is not None and (body.warning_days < 0 or body.warning_days > 90):
        raise HTTPException(status_code=400, detail="Warning days must be between 0 and 90")
    if rule_key not in _supplied_rules():
        raise HTTPException(status_code=404, detail="SLA rule not found")
    with pool.connection() as conn:
        ask_before_overwriting(conn, "core_sla_rules", body.model_dump(exclude_none=True), {"rule_key": rule_key}, logged=("sla_rule", rule_key))
        _require_warning_inside_target(conn, rule_key, body)
        row = conn.execute(
            "UPDATE core_sla_rules SET "
            "target_days = COALESCE(%s, target_days), "
            "warning_days = COALESCE(%s, warning_days), "
            "escalation_email = COALESCE(%s, escalation_email), "
            "auto_escalate = COALESCE(%s, auto_escalate), "
            "enabled = COALESCE(%s, enabled), "
            "updated_by = %s, updated_at = now() "
            "WHERE rule_key = %s "
            "RETURNING rule_key, label, module_id, target_days, warning_days, "
            "escalation_email, auto_escalate, enabled, updated_by, updated_at",
            (
                body.target_days,
                body.warning_days,
                body.escalation_email.strip() if body.escalation_email is not None else None,
                body.auto_escalate,
                body.enabled,
                user["username"],
                rule_key,
            ),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="SLA rule not found")
        record_audit(user["username"], "sla.update_rule", "sla_rule", rule_key, f"Updated SLA rule {rule_key}", conn=conn)
    return {**_row_to_rule(row), "days_set_in": _supplied_rules()[rule_key][1].days_set_in}


@router.get("/alerts", response_model=DeadlineAlertsOut, response_model_exclude_unset=True)
def get_sla_alerts(user: dict = Depends(_require_sla_viewer)):
    allowed_rules = _permitted_rules(user)
    with pool.connection() as conn:
        return evaluate_sla_alerts(conn, allowed_rules=allowed_rules)


def _who_gets_the_digest(conn: Conn) -> set[str]:
    """Everyone the digest would be sent to now, by the rules of `run_sla_escalation_digest`."""
    alerts = {a["rule_key"] for a in evaluate_sla_alerts(conn)["alerts"]}
    if not alerts:
        return set()
    to = {
        address.lower() for key, rule in _load_rules_map(conn).items()
        if key in alerts and rule["enabled"] and rule["auto_escalate"] and is_module_enabled(rule["module_id"])
        for address in parse_and_validate_forward_emails(rule["escalation_email"], strict=False)
    }
    return to | {address.lower() for address in resolve_event_recipients(conn, "sla_digest")}


def run_sla_escalation_digest() -> dict:
    if is_demo_mode():
        return {"sent": False, "recipient_count": 0, "overdue_count": 0, "warning_count": 0, "emailed_rules": [], "summary": []}
    with pool.connection() as conn:
        rules = _load_rules_map(conn)
        res = evaluate_sla_alerts(conn)
    alerts = res["alerts"]
    if not alerts:
        return {"sent": False, "recipient_count": 0, "overdue_count": 0, "warning_count": 0, "emailed_rules": [], "summary": []}

    forget("modules")  # one may have been turned off while the late cases were counted
    emailed_rules: list[str] = []
    recipient_count = 0
    summary_lines: list[str] = []
    for rk, rule in rules.items():
        if not rule["enabled"] or not rule["auto_escalate"] or not is_module_enabled(rule["module_id"]):
            continue
        r_alerts = [a for a in alerts if a["rule_key"] == rk]
        if not r_alerts:
            continue
        overdue = [a for a in r_alerts if a["severity"] == "overdue"]
        warning = [a for a in r_alerts if a["severity"] == "warning"]
        line = f"• {rule['label']}: {len(overdue)} overdue, {len(warning)} approaching deadline"
        summary_lines.append(line)

        recipients = parse_and_validate_forward_emails(rule["escalation_email"], strict=False)
        if recipients:
            detail_lines = [
                f"  - [{a['severity'].upper()}] {a['reference']} — {a['title']} (Due {in_words(a['due_date'])}, {a['days_remaining']}d)"
                for a in r_alerts[:25]
            ]
            queued = send_direct_email(
                recipients,
                f"SLA Escalation: {rule['label']} ({len(overdue)} overdue)",
                f"{line}\n\n" + "\n".join(detail_lines),
                link_path="/app#sla-rules",
            )
            if queued:
                emailed_rules.append(rk)
                recipient_count += queued

    if summary_lines:
        recipient_count += send_notification_email(
            "sla_digest",
            f"Daily SLA & Overdue Escalation Digest ({res['summary']['overdue']} overdue)",
            "Cross-module SLA & deadline summary:\n\n" + "\n".join(summary_lines),
            link_path="/app#sla-rules",
            actor="",
        )

    return {
        "sent": recipient_count > 0,
        "recipient_count": recipient_count,
        "overdue_count": res["summary"]["overdue"],
        "warning_count": res["summary"]["warning"],
        "emailed_rules": emailed_rules,
        "summary": summary_lines,
    }


@router.post("/run-digest", response_model=DigestRunOut, response_model_exclude_unset=True)
def trigger_sla_digest(
    user: dict = Depends(require_permission("settings.manage")),
):
    require_not_demo_mode("Running SLA escalation digest")
    with pool.connection() as conn:
        people = len(_who_gets_the_digest(conn)) if is_set_up(conn) else 0
    if people:
        ask_first(
            "deadline_digest", f"Email the deadline digest to {people} {'person' if people == 1 else 'people'} now?",
            because="They also get it by themselves every day. A sent email cannot be recalled.", button="Send Digest",
        )

    # A press that emails nobody may be repeated once somebody is chosen.
    if people and rate_limit.is_rate_limiting_enabled():
        tenant = tenancy.get_current_tenant_slug()
        allowed, _, _ = rate_limit.rate_limiter.check("sla_escalation_digest", tenant, 1, 300)
        if not allowed:
            raise HTTPException(
                status_code=429,
                detail="SLA escalation digest was recently sent. Please wait a few minutes before retrying.",
            )
    res = run_sla_escalation_digest()
    record_event(
        user["username"],
        "sla.run_digest",
        "sla_digest",
        "",
        f"recipients={res['recipient_count']}, overdue={res['overdue_count']}, warning={res['warning_count']}",
    )
    return res
