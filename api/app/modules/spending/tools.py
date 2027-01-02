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
"""What the assistant can look up about spending. It changes nothing here."""
from __future__ import annotations

import re
from typing import get_args

from ...refusals import Refusal
from ...registry.module_parts import AssistantTool
from ...registry.tool_call import ToolCall, ToolResult
from ...registry.tool_helpers import text_arg
from ...text.untrusted_text import wrap_untrusted
from ...values.civic_time import city_today
from ...values.dates import parse_optional_date, require_order
from ...values.money import format_cents
from . import claim_queries, queries
from .approvals import approval_answer, approval_detail
from .claims import claim_answer
from .payments import checks_compared
from .values import ClaimFilter, SpendingFilter

_MOST = 20
_MONTH = re.compile(r"\d{4}-(0[1-9]|1[0-2])")
_MAY_SEE = ("spending.view", "spending.manage")


def _filter(args: dict, allowed: tuple[str, ...]) -> str:
    """Refused when unknown, or the answer would be about all of them and not say so."""
    show = text_arg(args, "show")
    if show not in allowed:
        raise Refusal(f"show must be one of: {', '.join(filter(None, allowed))}")
    return show


def _told(a: dict) -> dict:
    """An approval as the list and the details both tell it."""
    return {
        "id": a["id"], "code": wrap_untrusted(a["code"]), "purpose": wrap_untrusted(a["purpose"]), "vendor": wrap_untrusted(a["vendor"]),
        "approved_in": wrap_untrusted(a["reference"]), "decided_on": a["decided_on"], "ends_on": a["ends_on"], "has_ended": bool(a["ended"]), "status": a["status"],
        "limit": a["limit"] or "No limit set", "limit_per_month": a["month_limit"], "limit_per_quarter": a["quarter_limit"],
        "spent": a["spent"], "left": a["left"], "percent_spent": a["percent"], "level": a["level"],
    }


def _list_spending_approvals(call: ToolCall) -> ToolResult:
    show = _filter(call.args, get_args(SpendingFilter))
    rows = queries.matching_approvals(call.conn, show=show, words=text_arg(call.args, "query"), limit=_MOST + 1, offset=0)
    today = city_today(call.conn)
    return {"ok": True, "more_were_found": len(rows) > _MOST, "approvals": [_told(approval_answer(row, today)) for row in rows[:_MOST]]}, None


def _get_spending_approval(call: ToolCall) -> ToolResult:
    found = approval_detail(call.conn, int(call.args["approval_id"]))
    return (
        {
            "ok": True,
            "approval": _told(found),
            "decisions": [
                {"decided_on": d["decided_on"], "approved_in": wrap_untrusted(d["reference"]), "limit": d["limit"] or "No limit set",
                 "limit_per_month": d["month_limit"], "limit_per_quarter": d["quarter_limit"]}
                for d in found["decisions"]
            ],
            "invoices": [
                {"number": wrap_untrusted(i["number"]), "invoiced_on": i["invoiced_on"], "amount": i["amount"], "note": wrap_untrusted(i["note"]),
                 "why_past_the_limit": wrap_untrusted(i["past_reason"])}
                for i in found["invoices"]
            ],
        },
        None,
    )


def _search_claims(call: ToolCall) -> ToolResult:
    args = call.args
    first, last = (parse_optional_date(text_arg(args, name), f"{name} must be a valid YYYY-MM-DD date") for name in ("start_date", "end_date"))
    require_order(first, last, "end_date is before start_date", "end_date")
    rows = claim_queries.claims(
        call.conn, show=_filter(args, get_args(ClaimFilter)), words=text_arg(args, "query"), limit=_MOST, offset=0, first=first, last=last,
    )
    count, cents = (rows[0]["found"], rows[0]["found_cents"]) if rows else (0, 0)
    return (
        {
            "ok": True, "how_many_were_found": count, "total_of_all_found": format_cents(cents),
            "claims": [
                {"number": c["number"], "claimed_on": c["claimed_on"], "vendor": wrap_untrusted(c["vendor"]), "description": wrap_untrusted(c["description"]),
                 "amount": c["amount"], "check_number": c["check_number"], "approved_in_the_report": bool(c["approved"]), "voided": bool(c["voided"]),
                 "counts_toward": wrap_untrusted(c["approval_purpose"]), "may_be_the_same_as": c["alike"]}
                for c in map(claim_answer, rows)
            ],
        },
        None,
    )


def _compare_checks_with_claims(call: ToolCall) -> ToolResult:
    month = text_arg(call.args, "month")
    if month and not _MONTH.fullmatch(month):
        raise Refusal("month must be written as YYYY-MM")
    found = checks_compared(call.conn, month)
    return (
        {
            "ok": True, "month": found["month"], "months_with_checks": found["months"], "total_paid": found["paid"], "total_claimed": found["claimed"],
            "check_numbers_passed_over": found["missing"],
            "amounts_that_differ": [
                {"check_number": d["number"], "vendor": wrap_untrusted(d["vendor"]), "voided": bool(d["voided"]), "paid": d["paid"], "claimed": d["claimed"], "claims": d["claims"]}
                for d in found["different"]
            ],
            "claims_without_a_check": [
                {"claim": c["number"], "vendor": wrap_untrusted(c["vendor"]), "claimed_on": c["claimed_on"], "amount": c["amount"]} for c in found["unpaid"]
            ],
            "payments_without_a_claim": [
                {"check_number": p["number"], "vendor": wrap_untrusted(p["vendor"]), "description": wrap_untrusted(p["description"]), "paid_on": p["paid_on"], "amount": p["amount"]}
                for p in found["without_claim"]
            ],
        },
        None,
    )


TOOLS: list[AssistantTool] = [
    AssistantTool(
        name="list_spending_approvals",
        description="Find what the council approved spending on: the purpose, vendor, limit, what is spent and what is left. "
                    "Amounts are only those of invoices entered here. Link [Spending Approvals](/app/spending).",
        handler=_list_spending_approvals,
        permissions=_MAY_SEE,
        parameters={
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Words that are all in the code, purpose, vendor, account or motion"},
                "show": {"type": "STRING", "enum": ["open", "near", "over", "closed"], "description": "Only these: 'near' has spent 80% or more of its limit, 'over' more than its limit. Leave it out for all"},
            },
        },
        changes_data=False,
    ),
    AssistantTool(
        name="get_spending_approval",
        description="One spending approval with each decision about its limit and its invoices.",
        handler=_get_spending_approval,
        permissions=_MAY_SEE,
        parameters={
            "type": "OBJECT",
            "properties": {"approval_id": {"type": "INTEGER", "description": "The id from list_spending_approvals"}},
            "required": ["approval_id"],
        },
        changes_data=False,
    ),
    AssistantTool(
        name="search_claims",
        description="Find claims (bills) from the imported Claims History reports, with the total of all that were found, such as what one vendor "
                    "billed in a year. Use total_of_all_found and never add up the list yourself: it has only the latest 20. Say which days it is "
                    "about, and that only imported reports count. Link [Claims](/app/claims).",
        handler=_search_claims,
        permissions=_MAY_SEE,
        parameters={
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Words that are all in the vendor, description, claim, check or account number. For a vendor, its most special word"},
                "start_date": {"type": "STRING", "description": "First day YYYY-MM-DD"},
                "end_date": {"type": "STRING", "description": "Last day YYYY-MM-DD"},
                "show": {"type": "STRING", "enum": ["not_counted", "look"], "description": "'not_counted' counts toward no approval yet, 'look' may have been entered twice or is not approved. Leave it out for all"},
            },
        },
        changes_data=False,
    ),
    AssistantTool(
        name="compare_checks_with_claims",
        description="Compare the checks of one month with the claims: amounts that differ, check numbers that were passed over, claims without a check "
                    "and payments without a claim. What it finds is for a person to look into and often has a simple reason, such as payroll: never "
                    "call it an error or fraud. Link [Checks Compared](/app/checks).",
        handler=_compare_checks_with_claims,
        permissions=_MAY_SEE,
        parameters={
            "type": "OBJECT",
            "properties": {"month": {"type": "STRING", "description": "YYYY-MM. Leave it out for the latest month with checks"}},
        },
        changes_data=False,
    ),
]
