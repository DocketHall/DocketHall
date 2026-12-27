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

"""Late fees, delinquency notices and their daily job."""

import json
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import NamedTuple

from fastapi import APIRouter, Depends, HTTPException
from psycopg import sql
from pydantic import BaseModel, Field

from ..stand_ins import SYSTEM
from .. import mail
from ..ask_first import ask_first
from ..audit import record_audit
from ..auth.config import is_demo_mode, require_not_demo_mode
from ..auth.sessions import require_permission
from ..civic_time import city_today
from ..db import pool
from ..field_errors import field_error
from ..money import format_cents, optional_amount
from ..payable import BillKind, LateFeeRule
from ..registry import is_feature_enabled, is_module_enabled, module_bill_kinds
from .account_balances import carry_charge_forward, lock_utility_accounts
from .bill_kinds import GENERAL_KINDS, find_bill_kind
from .bill_access import lookup_hint
from .bill_queries import NOT_SENT_YET
from .bill_status import LATE_FEE_LABEL, owed_cents
from .bills import BillType, _BILL_COLS, pay_link, require_bill_type_permission, require_billing_staff
from .models import BillingAutomationOut, LateFeesOut
from ..rows import Conn, returned_row
from ..two_editors import ask_before_overwriting
from ..dates import in_words
from ..words import counted


router = APIRouter()

_MAX_FLAT_FEE_CENTS = 100_000_000  # $1,000,000, as for utility late fees


def _flat_fee_cents(raw: str) -> int:
    cents = optional_amount(raw, "flat_fee")
    if cents > _MAX_FLAT_FEE_CENTS:
        raise field_error("A late fee cannot be more than $1,000,000", "flat_fee")
    return cents

class LateFeeIn(BaseModel):
    bill_type: BillType
    flat_fee: str = Field(default="10.00", max_length=32)
    percent_fee: float = Field(default=0.0, ge=0.0, le=50.0, allow_inf_nan=False)
    send_emails: bool = False


def _has_email(row) -> bool:
    return bool(row["payer_email"] and "@" in row["payer_email"])


def _late_fee_cents(row, flat_cents: int, pct: float, combine: bool) -> int:
    """The late fee for an overdue bill, or nothing when the bill has no balance left."""
    remaining_cents = owed_cents(row)
    if remaining_cents <= 0:
        return 0
    pct_cents = int((Decimal(remaining_cents) * Decimal(str(pct)) / 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return flat_cents + pct_cents if combine else (flat_cents if flat_cents > 0 else pct_cents)


def _charge_late_fee(conn: Conn, row, fee_cents: int) -> str | None:
    """Add the fee to a bill. Gives what is now owed, or None when the bill no longer takes a fee."""
    cur_cents = row["amount_due_cents"] or 0
    new_total_cents = cur_cents + fee_cents
    items = list(row["line_items"] or []) or [{"label": row["description"] or "Principal Balance", "amount": format_cents(cur_cents)}]
    items.append({"label": LATE_FEE_LABEL, "amount": format_cents(fee_cents)})
    updated = conn.execute(
        "UPDATE municipal_bills SET amount_due_cents = %s, line_items = %s::jsonb, late_fee_applied = TRUE, updated_at = now() "
        "WHERE id = %s AND late_fee_applied = FALSE AND payment_status IN ('unpaid', 'partial') RETURNING id",
        (new_total_cents, json.dumps(items), row["id"]),
    ).fetchone()
    if not updated:
        return None
    if row["bill_type"] == "utility" and row["account_number"]:
        carry_charge_forward(conn, row["account_number"].strip(), Decimal(fee_cents) / 100)
    return format_cents(new_total_cents - (row["amount_paid_cents"] or 0))


# Recipient, subject, body, and the bill's id and reference number.
LateFeeEmail = tuple[str, str, str, int, str]


def _bill_noun(row) -> str:
    """What the payer would call it."""
    return "Citation" if row["bill_type"] == "citation" else "Bill"


def _how_to_pay(row) -> str:
    return f"{lookup_hint(row['bill_type'], row['reference_number'])} Or contact City Hall to pay."


def _late_fee_email(row, fee_cents: int, now_owed: str) -> LateFeeEmail:
    ref_num = row["reference_number"]
    paid = f", after the {format_cents(row['amount_paid_cents'])} already paid" if row["amount_paid_cents"] else ""
    subj = f"Past-Due Notice & Late Fee — {ref_num}"
    body_txt = f"Hello {row['payer_name'] or 'Resident'},\n\n{_bill_noun(row)} {ref_num} (originally due {in_words(row['due_date'])}) is past due. A late fee of {format_cents(fee_cents)} has been applied. New total due: {now_owed}{paid}.\n\n{_how_to_pay(row)}"
    return row["payer_email"], subj, body_txt, row["id"], ref_num


def _charge_overdue(
    conn: Conn, rows: list, flat_cents: int, pct: float, combine: bool, send_emails: bool
) -> tuple[int, list[LateFeeEmail]]:
    """Charge each overdue bill. Gives the number charged and the emails to send."""
    applied = 0
    pending_emails: list[LateFeeEmail] = []
    for r in rows:
        fee_cents = _late_fee_cents(r, flat_cents, pct, combine)
        if fee_cents <= 0:
            continue
        now_owed = _charge_late_fee(conn, r, fee_cents)
        if now_owed is None:
            continue
        applied += 1
        if send_emails and _has_email(r):
            pending_emails.append(_late_fee_email(r, fee_cents, now_owed))
    return applied, pending_emails


def _require_explicit_targets(allowed_bill_types, send_emails: bool, deferred_emails: list | None) -> None:
    if allowed_bill_types is None:
        raise ValueError("allowed_bill_types must be explicitly provided")
    if send_emails and deferred_emails is None:
        raise ValueError("deferred_emails must be provided when send_emails=True")


def _past_due(conn: Conn, kinds: set[str] | frozenset[str], cutoff: date, *, not_sent: bool = False) -> tuple[sql.Composable, tuple]:
    """The bills that a late fee or a reminder can be about: the condition of a query, and its values.

    `not_sent` gives those that are left alone instead, because their customers have not been told what they owe.
    While outgoing email is not set up nobody can email them, so they count as sent, as for a customer without an address.
    """
    held = NOT_SENT_YET if mail.is_set_up(conn) else "FALSE"
    return sql.SQL(
        "payment_status IN ('unpaid', 'partial') "
        "AND due_date ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' AND due_date < %s AND bill_type = ANY(%s) "
        "AND dispute_status NOT IN ('contested', 'dismissed', 'waived') AND "
        + ("" if not_sent else "NOT ") + f"({held}) "
    ), (cutoff.isoformat(), sorted(kinds))


def _overdue(conn: Conn, kinds: set[str] | frozenset[str], cutoff: date, *, not_sent: bool = False) -> tuple[sql.Composable, tuple]:
    """The bills that a late fee is due on: the end of a query, and its values."""
    past_due, params = _past_due(conn, kinds, cutoff, not_sent=not_sent)
    return sql.SQL("FROM municipal_bills WHERE late_fee_applied = FALSE AND {}").format(past_due), params


class _Planned(NamedTuple):
    """What a run would do now."""

    bills: int = 0
    cents: int = 0
    emails: int = 0
    not_sent: int = 0  # overdue statements that are left out, because their customers were not told of them

    def plus(self, other: "_Planned") -> "_Planned":
        return _Planned(self.bills + other.bills, self.cents + other.cents, self.emails + other.emails, self.not_sent + other.not_sent)

    def left_out(self) -> str:
        """What to tell staff about those, or ""."""
        if not self.not_sent:
            return ""
        return f"{counted(self.not_sent, 'overdue statement is', 'overdue statements are')} left out until emailed to the customer."


def _plan(conn: Conn, kinds: set[str], rule: LateFeeRule) -> _Planned:
    """Count what `apply_late_fees_impl` would charge with this rule. Locks and changes nothing."""
    overdue, params = _overdue(conn, kinds, _late_after(conn, rule.grace_days))
    mail_on = mail.is_set_up(conn)
    planned = _Planned()
    for row in conn.execute(sql.SQL("SELECT {} {}").format(sql.SQL(_BILL_COLS), overdue), params).fetchall():
        cents = _late_fee_cents(row, rule.flat_cents, rule.percent, rule.combine)
        if cents > 0:
            planned = planned.plus(_Planned(1, cents, int(mail_on and _has_email(row))))
    overdue, params = _overdue(conn, kinds, _late_after(conn, rule.grace_days), not_sent=True)
    return planned.plus(_Planned(not_sent=returned_row(conn.execute(sql.SQL("SELECT count(*) AS n {}").format(overdue), params))["n"]))


def _late_after(conn: Conn, grace_days: int) -> date:
    return city_today(conn) - timedelta(days=max(0, grace_days))


def _ask_to_charge(title: str, planned: _Planned, *, when: str, send_emails: bool, button: str) -> None:
    """One question for every way staff start late fees. Nothing to charge, nothing to ask."""
    if not planned.bills:
        return
    emails = planned.emails if send_emails else 0
    ask_first(
        "charge_late_fees",
        title,
        because=[
            f"{when} adds late fees of {format_cents(planned.cents)} in total to {counted(planned.bills, 'overdue bill')}.",
            planned.left_out(),
            f"{counted(emails, 'email')} will be sent." if emails else "Nobody will be emailed.",
            "A late fee cannot be taken off a bill on its own.",
        ],
        button=button,
        danger=True,
    )


def charge_now(conn: Conn, bill_type: str, rule: LateFeeRule, *, label: str, send_emails: bool, username: str) -> dict:
    """Charge what staff start by hand, once they have agreed to how many bills and how much. Emails are saved with the fees."""
    if not rule.flat_cents and not rule.percent:
        raise field_error("Enter a late fee above zero", "flat_fee")
    kinds = {bill_type}
    planned = _plan(conn, kinds, rule)
    _ask_to_charge(
        f"Apply {label.lower()} late fees now?", planned,
        when="This", send_emails=send_emails, button="Apply late fees",
    )
    emails: list[LateFeeEmail] = []
    applied = apply_late_fees_impl(
        conn, rule.flat_cents, rule.percent, grace_days=rule.grace_days, send_emails=send_emails, actor=username,
        allowed_bill_types=kinds, deferred_emails=emails, combine=rule.combine,
    )
    return {"applied": applied, "emailed": send_late_fee_emails(conn, emails), "left_out": planned.left_out()}


def _lock_overdue_accounts(conn: Conn, overdue: sql.Composable, params: tuple) -> None:
    accounts = conn.execute(
        sql.SQL("SELECT DISTINCT account_number {} AND bill_type = 'utility'").format(overdue), params
    ).fetchall()
    lock_utility_accounts(conn, [a[0] for a in accounts])


def apply_late_fees_impl(
    conn: Conn,
    flat_cents: int,
    pct: float,
    grace_days: int = 0,
    send_emails: bool = True,
    actor: str = SYSTEM,
    allowed_bill_types: set[str] | frozenset[str] | None = None,
    deferred_emails: list[LateFeeEmail] | None = None,
    combine: bool = False,
) -> int:
    """Charge one late fee per overdue bill: `flat_cents`, else `pct`, or both when `combine` is set.

    Gives the number charged. The emails go into `deferred_emails`, for `send_late_fee_emails`.
    """

    _require_explicit_targets(allowed_bill_types, send_emails, deferred_emails)
    if not allowed_bill_types:
        return 0
    overdue, overdue_params = _overdue(conn, allowed_bill_types, _late_after(conn, grace_days))
    with conn.transaction():
        if "utility" in allowed_bill_types:
            _lock_overdue_accounts(conn, overdue, overdue_params)
        rows = conn.execute(
            sql.SQL("SELECT {} {} FOR UPDATE SKIP LOCKED").format(sql.SQL(_BILL_COLS), overdue), overdue_params
        ).fetchall()
        applied, pending_emails = _charge_overdue(conn, rows, flat_cents, pct, combine, send_emails)
    if deferred_emails is not None:
        deferred_emails.extend(pending_emails)
    if applied > 0:
        record_audit(actor, "bill.apply_late_fees", "municipal_bills", "late_fees", f"Applied late fees to {counted(applied, 'overdue bill')}", conn=conn)
    return applied


_NOTICE_DATE = "last_delinquency_notice_date"


def _mark_reminded(conn: Conn, bill_id: int) -> None:
    """Note that the payer was told today, so that no reminder follows for DELINQUENCY_NOTICE_REPEAT_DAYS."""
    conn.execute(
        "UPDATE municipal_bills SET statement_meta = "
        "CASE WHEN jsonb_typeof(statement_meta) = 'object' THEN statement_meta ELSE '{}'::jsonb END || %s::jsonb, "
        "updated_at = now() WHERE id = %s",
        (json.dumps({_NOTICE_DATE: city_today(conn).isoformat()}), bill_id),
    )


def send_late_fee_emails(conn: Conn, emails: list[LateFeeEmail]) -> int:
    """Queue the late fee notices with the fees. Gives how many were really queued.

    A late fee notice is also the bill's reminder, so one run does not email a payer twice about it.
    """
    queued = 0
    for recipient, subj, body_txt, bill_id, ref_num in emails:
        if mail.send_direct_email([recipient], subj, body_txt, link_path=pay_link(ref_num), conn=conn):
            _mark_reminded(conn, bill_id)
            queued += 1
    return queued


@router.post("/bills/apply-late-fees", response_model=LateFeesOut, response_model_exclude_unset=True)
def apply_late_fees(
    body: LateFeeIn,
    user: dict = Depends(require_billing_staff),
):
    # audit-exempt: apply_late_fees_impl calls record_audit()

    require_bill_type_permission(user, body.bill_type)
    kind = find_bill_kind(body.bill_type)
    if kind and kind.late_fee_feature and not is_feature_enabled(kind.module, kind.late_fee_feature):
        raise HTTPException(status_code=404, detail=f"{kind.label} late fees are turned off")
    if body.send_emails:
        require_not_demo_mode("Sending late fee emails")
    rule = LateFeeRule(_flat_fee_cents(body.flat_fee), body.percent_fee, grace_days=0)
    with pool.connection() as conn, conn.transaction():
        return charge_now(
            conn, body.bill_type, rule, label=kind.label if kind else body.bill_type, send_emails=body.send_emails, username=user["username"],
        )


class BillingAutomationIn(BaseModel):
    auto_late_fees_enabled: bool = False
    grace_days: int = Field(default=5, ge=0, le=90)
    flat_fee: str = Field(default="$15.00", max_length=32)
    percent_fee: float = Field(default=0.0, ge=0.0, le=50.0, allow_inf_nan=False)
    delinquency_notice_days: int = Field(default=15, ge=1, le=180)
    send_emails: bool = True


@router.get("/automation-settings", response_model=BillingAutomationOut, response_model_exclude_unset=True)
def get_billing_automation_settings(_: dict = Depends(require_billing_staff)):
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT auto_late_fees_enabled, grace_days, flat_fee_cents, percent_fee, delinquency_notice_days, send_emails "
            "FROM billing_automation_settings WHERE id = 1"
        ).fetchone()
    if not row:
        return {**BillingAutomationIn().model_dump(), "own_rules": _kinds_with_own_rule()}
    return {
        "auto_late_fees_enabled": bool(row["auto_late_fees_enabled"]),
        "grace_days": row["grace_days"],
        "flat_fee": format_cents(row["flat_fee_cents"]),
        "percent_fee": float(row["percent_fee"] or 0.0),
        "delinquency_notice_days": row["delinquency_notice_days"],
        "send_emails": bool(row["send_emails"]),
        "own_rules": _kinds_with_own_rule(),
    }


def _ask_before_the_next_run(conn: Conn, rule: LateFeeRule, send_emails: bool) -> None:
    """Saving is enough to charge people: the daily run starts by itself."""
    planned = _Planned()
    for kinds, fee in _rules_by_kind(conn, _kinds_charged_daily(), rule):
        planned = planned.plus(_plan(conn, kinds, fee))
    _ask_to_charge(
        "Charge late fees automatically?", planned,
        when="The next daily run", send_emails=send_emails, button="Save and charge late fees",
    )


@router.put("/automation-settings", response_model=BillingAutomationOut, response_model_exclude_unset=True)
def update_billing_automation_settings(body: BillingAutomationIn, user: dict = Depends(require_permission("billing.manage"))):
    require_not_demo_mode("Updating billing automation settings")
    flat_cents = _flat_fee_cents(body.flat_fee)
    with pool.connection() as conn, conn.transaction():
        ask_before_overwriting(
            conn, "billing_automation_settings", {**body.model_dump(exclude={"flat_fee"}), "flat_fee_cents": flat_cents}, {"id": 1},
            logged=("billing_automation", "1"),
        )
        if body.auto_late_fees_enabled:
            _ask_before_the_next_run(conn, LateFeeRule(flat_cents, body.percent_fee, body.grace_days), body.send_emails)
        conn.execute(
            "INSERT INTO billing_automation_settings "
            "(id, auto_late_fees_enabled, grace_days, flat_fee_cents, percent_fee, delinquency_notice_days, send_emails, updated_at) "
            "VALUES (1, %s, %s, %s, %s, %s, %s, now()) "
            "ON CONFLICT (id) DO UPDATE SET "
            "auto_late_fees_enabled = EXCLUDED.auto_late_fees_enabled, "
            "grace_days = EXCLUDED.grace_days, "
            "flat_fee_cents = EXCLUDED.flat_fee_cents, "
            "percent_fee = EXCLUDED.percent_fee, "
            "delinquency_notice_days = EXCLUDED.delinquency_notice_days, "
            "send_emails = EXCLUDED.send_emails, "
            "updated_at = now()",
            (
                body.auto_late_fees_enabled,
                body.grace_days,
                flat_cents,
                body.percent_fee,
                body.delinquency_notice_days,
                body.send_emails,
            ),
        )
    flat_fee = format_cents(flat_cents)
    record_audit(
        user["username"], "billing.automation_updated", "billing_automation", "1",
        f"Automatic late fees {'on' if body.auto_late_fees_enabled else 'off'}: {flat_fee} or {body.percent_fee:g}% after {counted(body.grace_days, 'day')}, "
        f"emails {'on' if body.send_emails else 'off'}, reminders after {counted(body.delinquency_notice_days, 'day')}",
    )
    return {**body.model_dump(), "flat_fee": flat_fee, "own_rules": _kinds_with_own_rule()}


# An unpaid bill is reminded about at most this often, not on every daily run.
DELINQUENCY_NOTICE_REPEAT_DAYS = 30


def _kinds_charged_daily() -> list[BillKind]:
    """The types of bills whose module, and late fees, are on."""
    kinds = [
        kind
        for kind in module_bill_kinds()
        if is_module_enabled(kind.module)
        and (not kind.late_fee_feature or is_feature_enabled(kind.module, kind.late_fee_feature))
    ]
    if is_module_enabled("licensing") or is_module_enabled("permits"):
        kinds.extend(GENERAL_KINDS)
    return kinds


def _kinds_with_own_rule() -> list[str]:
    return [kind.label for kind in _kinds_charged_daily() if kind.late_fee_rule]


def _rules_by_kind(conn: Conn, kinds: list[BillKind], rule: LateFeeRule) -> list[tuple[set[str], LateFeeRule]]:
    """The types of bills with the late fee each gets: their module's own, or else `rule`.

    Those with accounts come first, because accounts are locked before any bill.
    """
    own = [({kind.bill_type}, kind.late_fee_rule(conn)) for kind in sorted(kinds, key=lambda k: not k.accounts) if kind.late_fee_rule]
    others = {kind.bill_type for kind in kinds if not kind.late_fee_rule}
    return [*own, (others, rule)] if others else own


def _send_delinquency_notices(conn: Conn, bill_types: set[str], delinq_days: int) -> int:
    """Remind the payers who are due for it. A bill is marked as reminded only once its reminder is queued."""
    today = city_today(conn)
    past_due, params = _past_due(conn, bill_types, today - timedelta(days=max(1, delinq_days)))
    repeat_cutoff = (today - timedelta(days=DELINQUENCY_NOTICE_REPEAT_DAYS)).isoformat()
    overdue = conn.execute(
        sql.SQL(
            "SELECT {} FROM municipal_bills WHERE {} "
            "AND COALESCE(statement_meta->>'last_delinquency_notice_date', '') <= %s "
            "FOR UPDATE SKIP LOCKED"
        ).format(sql.SQL(_BILL_COLS), past_due),
        (*params, repeat_cutoff),
    ).fetchall()
    sent = 0
    for r in overdue:
        if not _has_email(r):
            continue
        ref_num = r["reference_number"]
        queued = mail.send_direct_email(
            [r["payer_email"]],
            f"Delinquency Notice — {ref_num}",
            f"Hello {r['payer_name'] or 'Resident'},\n\n{_bill_noun(r)} {ref_num} (due {in_words(r['due_date'])}) has not been paid in full. "
            f"Current amount due: {format_cents(owed_cents(r))}. Please pay it now.\n\n{_how_to_pay(r)}",
            link_path=pay_link(ref_num),
            conn=conn,
        )
        if not queued:
            continue
        _mark_reminded(conn, r["id"])
        sent += 1
    return sent


def _charge_by_rule(
    conn: Conn, kinds: list[BillKind], rule: LateFeeRule, send_emails: bool, deferred_emails: list[LateFeeEmail]
) -> int:
    applied = 0
    for bill_types, fee in _rules_by_kind(conn, kinds, rule):
        applied += apply_late_fees_impl(
            conn,
            fee.flat_cents,
            fee.percent,
            grace_days=fee.grace_days,
            send_emails=send_emails,
            actor=SYSTEM,
            allowed_bill_types=bill_types,
            deferred_emails=deferred_emails,
            combine=fee.combine,
        )
    return applied


def run_daily_late_fees_and_delinquency() -> dict:
    """Apply configured automatic late fees and send delinquency notices for overdue bills."""

    if is_demo_mode():
        return {"enabled": False, "late_fees_applied": 0, "delinquency_notices": 0}
    kinds = _kinds_charged_daily()
    enabled_bill_types = {kind.bill_type for kind in kinds}
    if not enabled_bill_types:
        return {"enabled": False, "late_fees_applied": 0, "delinquency_notices": 0}

    deferred_late_fee_emails: list[LateFeeEmail] = []
    with pool.connection() as conn, conn.transaction():
        cfg = conn.execute(
            "SELECT auto_late_fees_enabled, grace_days, flat_fee_cents, percent_fee, delinquency_notice_days, send_emails "
            "FROM billing_automation_settings WHERE id = 1"
        ).fetchone()
        if not cfg or not cfg["auto_late_fees_enabled"]:
            return {"enabled": False, "late_fees_applied": 0, "delinquency_notices": 0}
        rule = LateFeeRule(cfg["flat_fee_cents"] or 0, float(cfg["percent_fee"] or 0.0), int(cfg["grace_days"] or 0))
        delinq_days = int(cfg["delinquency_notice_days"] or 15)
        send_emails = bool(cfg["send_emails"])

        applied = _charge_by_rule(conn, kinds, rule, send_emails, deferred_late_fee_emails)
        emailed = send_late_fee_emails(conn, deferred_late_fee_emails)
        delinq_sent = _send_delinquency_notices(conn, enabled_bill_types, delinq_days) if send_emails else 0
    return {"enabled": True, "late_fees_applied": applied, "late_fee_emails": emailed, "delinquency_notices": delinq_sent}
