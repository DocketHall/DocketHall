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

"""Plants small bugs in a copy of the app and says which ones no test noticed.

Coverage shows that a line ran in a test, not that the test would fail if the line were wrong. This makes a line wrong
(``<`` becomes ``<=``, a check is skipped, a condition leaves a query) and runs the tests that use it. If they still
pass, a real mistake there would pass too. See "Planted bugs" in tests/README.md.

The bugs are worked out from the code, so new code gets them too. Each belongs to one week of a cycle of
``WEEKS_IN_CYCLE``, and the files take turns, so running out of time skips no file.

Each area of a weekly run saves what got past (``--save``), and ``--issue`` puts them together for one GitHub issue.

A pull request is checked in the same way, but only in the lines it changes (``--changed-since``). It fails when a bug
gets past in the code of ``BLOCKING_AREAS``, or in any query that loses the one record it was given (``id = %s``), or when
one of these could not be tried; the others are only reported. ``--plan`` says whether there is anything to try,
``--measure`` runs one share of the tests to learn which of them run those lines, and ``--measured`` plants the bugs once
every share is done. ``PLANT_SHARE=2/3`` plants only the second of three shares.
"""

from __future__ import annotations

import argparse
import ast
import html
import io
import json
import os
import queue
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import tokenize
import zlib
from collections import Counter, defaultdict
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEEKS_IN_CYCLE = 4
# Tests are run quickest first, and those past this many seconds are left out. The report says when that happened.
MOST_TEST_SECONDS = 90
# GitHub refuses a longer issue body than 65,536 characters.
MOST_ISSUE_CHARACTERS = 65_000
# A pull request has few bugs, so each may have more of the tests than in a weekly run.
MOST_TEST_SECONDS_FOR_A_CHANGE = 180

# What each area changes, and the tests that should notice. Paths are relative to api/app and tests.
AREAS: dict[str, tuple[list[str], list[str]]] = {
    "money": (
        ["values/money.py", "values/fee_formulas.py", "payments", "modules/permits/fees/catalog_fees.py", "modules/reservations/booking_fees.py", "modules/permits/fees/totals.py", "modules/permits/fees/routes.py", "modules/permits/fees/ledger.py",
         "modules/permits/fees/changes.py", "modules/utilities/rates.py", "modules/spending/totals.py",
         "modules/utilities/billing.py", "modules/utilities/balances.py", "modules/utilities/tax_certification.py",
         "modules/utilities/tax_certification_queries.py"],
        ["features/payments", "features/spending", "features/calendar/test_rental_prices.py", "features/permits/test_item_fee_formulas.py", "features/permits/test_fees.py", "features/permits/test_fee_override.py",
         "features/permits/test_item_fees.py", "features/permits/test_calculated_fees_to_the_cent.py",
         "features/permits/test_review_and_fees.py", "features/permits/test_payment_requests.py",
         "features/permits/test_contact_and_amounts.py", "features/permits/test_printed_papers.py"],
    ),
    "sign-in": (
        ["auth", "sign_in", "accounts/users.py", "limits/lookup_guard.py", "limits/rate_limit.py", "messages/confirm_pages.py"],
        ["features/accounts", "platform/test_personal_access_tokens.py", "platform/test_rate_limits.py", "platform/test_lookup_limits.py",
         "platform/test_lockout_cleanup.py", "platform/test_email_confirmation.py", "platform/test_forgetting_expired_rows.py",
         "features/payments/test_oversized_answers.py"],
    ),
    "who sees what": (
        ["auth/roles.py", "mcp", "tenancy", "db/tenant_state.py", "db/__init__.py", "storage", "registry/feature_gate.py", "accounts/my_account.py", "accounts/my_account_queries.py", "people/residency.py",
         "accounts/residency_routes.py", "modules/complaints/messages.py", "modules/agendas/council_submissions.py", "modules/agendas/submission_queries.py",
         "modules/permits/access.py", "modules/permits/loading.py", "modules/permits/inspections/certificates.py"],
        ["platform/test_other_peoples_records.py", "platform/test_city_separation.py", "platform/test_tenancy.py",
         "platform/test_personal_access_tokens.py", "platform/test_mcp_server.py",
         "platform/test_tenant_history.py", "platform/test_storage.py", "platform/test_stored_files.py",
         "platform/test_object_keys.py", "platform/test_public_privacy.py", "platform/test_every_feature_switch.py",
         "platform/test_city_base_url.py", "platform/test_city_addresses.py", "platform/test_database_login.py",
         "features/accounts/test_role_permissions.py", "features/accounts/test_verified_addresses.py",
         "features/accounts/test_saved_addresses.py", "features/complaints/test_messages.py",
         "features/complaints/test_who_sees_what.py", "features/agendas/test_files_on_proposals.py",
         "features/agendas/test_council_submissions.py", "features/agendas/test_deciding_proposals.py",
         "features/agendas/test_who_may_propose.py", "features/permits/test_printed_papers.py",
         "features/permits/test_drafts.py", "features/permits/test_links_and_renewals.py",
         "platform/test_document_uploads.py", "features/permits/test_workflow_steps_and_gates.py",
         "features/permits/test_planning_data.py", "features/permits/test_applying.py"],
    ),
    "deletion": (
        ["audit/__init__.py", "messages/outbox.py", "messages/outbox_queries.py", "backup/offsite.py", "backup/storage_admin.py", "backup/queries.py", "modules/complaints/retention.py",
         "modules/records/queries.py", "modules/reservations/queries.py"],
        ["features/backup", "features/records", "features/complaints/test_deleting_a_complaint.py",
         "platform/test_forgetting_expired_rows.py", "platform/test_audit_entries.py", "platform/test_audit_log.py",
         "features/calendar", "features/integrations/test_outbox.py", "features/integrations/test_webhook_deliveries.py",
         "features/integrations/test_webhooks.py", "platform/test_worker.py", "platform/test_email_confirmation.py"],
    ),
    # What else could lose a record or show it to the wrong person, in the four biggest programs.
    "records": (
        ["modules/records/documents.py", "modules/records/files.py", "modules/records/requests.py",
         "modules/records/request_routes.py", "modules/records/document_routes.py", "modules/records/pages.py"],
        ["features/records", "features/agendas/test_archive_to_records.py", "platform/test_other_peoples_records.py",
         "platform/test_public_privacy.py", "platform/test_stored_files.py", "platform/test_city_separation.py",
         "platform/test_document_uploads.py",
         "features/assistant/test_what_residents_can_find.py", "features/assistant/test_tools.py",
         "features/website/test_public_visibility.py"],
    ),
    "permits": (
        ["modules/permits/documents/documents.py", "modules/permits/documents/queries.py",
         "modules/permits/parcels/queries.py", "modules/permits/parcels/surveys.py", "modules/permits/contractors/document_routes.py",
         "modules/permits/contractors/uploads.py", "modules/permits/contractors/self_routes.py", "modules/permits/applications/queries.py",
         "modules/permits/related_records.py", "modules/permits/parcels/views.py", "modules/permits/link_routes.py",
         "modules/permits/messages.py", "modules/permits/queries.py"],
        ["features/permits/test_applicant_limits.py", "features/permits/test_applicant_uploads_by_status.py", "features/permits/test_applying.py",
         "features/permits/test_contractor_insurance.py", "features/permits/test_contractor_privacy.py", "features/permits/test_document_checklist.py",
         "features/permits/test_documents_and_surveys.py", "features/permits/test_downloads.py", "features/permits/test_drafts.py",
         "features/permits/test_input_limits.py", "features/permits/test_links_and_renewals.py", "features/permits/test_one_permit_at_a_time.py",
         "features/permits/test_parcel_privacy.py",
         "features/permits/test_parcels_and_exports.py", "features/permits/test_survey_for_a_deleted_parcel.py", "features/permits/test_survey_history.py",
         "features/permits/test_survey_removal.py", "platform/test_other_peoples_records.py", "platform/test_public_privacy.py",
         "platform/test_document_uploads.py", "platform/test_city_separation.py",
         "features/licensing/test_contractor_self_service.py", "features/licensing/test_contractors.py",
         "features/licensing/test_expiry_and_approval.py", "features/backup/test_contractor_files.py",
         "features/permits/test_what_the_assistant_finds.py"],
    ),
    "complaints": (
        ["modules/complaints/case_view.py", "modules/complaints/casework.py", "modules/complaints/documents.py",
         "modules/complaints/filing.py", "modules/complaints/listings.py", "modules/complaints/public.py",
         "modules/complaints/queries.py", "modules/complaints/work_orders.py", "modules/complaints/work_order_queries.py"],
        ["features/complaints", "platform/test_other_peoples_records.py", "platform/test_public_privacy.py",
         "platform/test_city_separation.py", "platform/test_document_uploads.py",
         "features/assistant/test_tools.py", "features/assistant/test_tool_permissions.py",
         "features/assistant/test_what_the_public_assistant_tells.py"],
    ),
    "agendas": (
        ["modules/agendas/public_agenda.py", "modules/agendas/queries.py", "modules/agendas/listings.py",
         "modules/agendas/text_search.py", "modules/agendas/publishing.py", "modules/agendas/deleting.py",
         "modules/agendas/item_documents.py", "modules/agendas/submission_documents.py", "modules/agendas/submission_review.py",
         "modules/agendas/uploaded_pdfs.py", "modules/agendas/comments.py", "modules/agendas/backlog.py",
         "modules/agendas/member_names.py", "modules/agendas/item_queries.py", "modules/agendas/item_document_queries.py",
         "modules/agendas/comment_queries.py", "modules/agendas/backlog_queries.py", "modules/agendas/meeting_queries.py"],
        ["features/agendas", "platform/test_other_peoples_records.py", "platform/test_public_privacy.py",
         "platform/test_city_separation.py", "platform/test_agenda_and_settings_staff.py",
         "features/assistant/test_agenda_tools.py", "features/assistant/test_agenda_visibility.py",
         "features/assistant/test_tools.py", "features/assistant/test_tool_permissions.py"],
    ),
    # Other money: what residents buy by themselves, and fees worked out from a project's value.
    "sales": (
        ["modules/spots/answers.py", "modules/spots/buying.py", "modules/spots/online_payments.py", "modules/spots/orders.py",
         "modules/spots/reconciliation.py", "modules/spots/staff_orders.py", "modules/reservations/online_payments.py",
         "modules/permits/fees/value_fees.py"],
        ["features/calendar", "features/payments/test_who_may_check_out.py", "features/payments/test_checkout.py",
         "features/payments/test_stripe.py", "features/payments/test_stripe_webhook.py", "features/payments/test_refunds_and_corrections.py",
         "features/payments/test_disputes_and_stripe_refunds.py", "features/payments/test_crediting_captured_payments.py",
         "features/payments/test_reconciliation_of_bookings.py", "features/payments/test_reservation_return_pages.py",
         "features/permits/test_fees_by_project_value.py", "features/permits/test_calculated_fees_to_the_cent.py",
         "features/assistant/test_what_can_be_rented.py", "platform/test_other_peoples_records.py", "platform/test_city_separation.py",
         "platform/test_tokens_are_not_their_owner.py"],
    ),
    # Licensing, citations, and what the assistant may do for a person.
    "licensing": (
        ["modules/permits/contractors/licenses.py", "modules/permits/contractors/queries.py", "modules/permits/renewals/queries.py",
         "modules/permits/compliance/queries.py", "modules/permits/contractors/routes.py", "modules/permits/contractors/changes.py",
         "modules/permits/compliance/programs.py", "modules/permits/compliance/rows.py", "modules/permits/compliance/certificate.py",
         "modules/permits/renewals/renewing.py", "modules/permits/licensing_handlers.py", "modules/permits/spreadsheet_imports.py"],
        ["features/licensing", "features/permits/test_contractor_insurance.py", "features/permits/test_contractor_privacy.py",
         "features/permits/test_links_and_renewals.py", "features/permits/test_renewal_visibility.py",
         "features/permits/test_spreadsheet_imports.py", "features/permits/test_deadline_dates.py",
         "features/permits/test_parcels_and_exports.py", "features/permits/test_printed_papers.py",
         "features/assistant/test_contractors_and_bills.py", "features/assistant/test_tool_permissions.py",
         "features/assistant/test_tools.py", "features/backup/test_contractor_files.py",
         "platform/test_other_peoples_records.py", "platform/test_public_privacy.py", "platform/test_city_separation.py",
         "platform/test_every_feature_switch.py"],
    ),
    "citations": (
        ["modules/citations", "modules/complaints/violation_notices.py", "modules/complaints/enforcement.py",
         "modules/complaints/reinspections.py"],
        ["features/payments/test_citations.py", "features/payments/test_public_bills.py", "features/payments/test_my_bills.py",
         "features/payments/test_late_fees.py", "features/payments/test_bill_import.py", "features/payments/test_types_of_bill.py",
         "features/payments/test_bill_permissions.py", "features/payments/test_payment_rules.py",
         "features/complaints", "features/licensing/test_code_case_privacy.py",
         "features/assistant/test_contractors_and_bills.py", "features/assistant/test_bill_tools.py",
         "features/assistant/test_tool_permissions.py", "features/assistant/test_tools.py",
         "features/assistant/test_untrusted_text.py", "features/integrations/test_bell_sections.py",
         "features/integrations/test_action_items.py", "platform/test_other_peoples_records.py",
         "platform/test_public_privacy.py", "platform/test_city_separation.py", "platform/test_every_feature_switch.py"],
    ),
    # The assistant itself: who may use which tool, and what waits for the person to confirm it.
    "assistant": (
        ["ai_assistant", "modules/ai_assistant_module.py", "modules/ai_assistant_tools.py", "registry/tool_call.py", "registry/tool_helpers.py",
         "text/untrusted_text.py"],
        ["features/assistant", "features/payments/test_assistant_payments.py",
         "features/permits/test_what_the_assistant_finds.py", "platform/test_city_separation.py",
         "platform/test_demo_restrictions.py", "platform/test_demo_mode.py", "platform/test_server_secrets.py",
         "platform/test_rate_limits.py", "platform/test_every_feature_switch.py"],
    ),
    # What each tool then does to the records. Licensing's and citations' are in their own areas.
    "assistant actions": (
        [*(f"modules/{module}/{name}.py"
           for module in ("agendas", "calendar", "codification", "communications", "complaints", "permits", "records",
                          "reservations")
           for name in ("tools", "handlers")), "modules/utilities/tools.py"],
        ["features/assistant", "features/payments/test_assistant_payments.py",
         "features/permits/test_what_the_assistant_finds.py", "features/permits/test_ai_reviews.py",
         "features/agendas/test_files_waiting_for_a_meeting.py", "features/codification/test_looking_up_sections.py",
         "platform/test_city_separation.py", "platform/test_demo_restrictions.py"],
    ),
}
# Tests that ask every route, whatever part of the app it belongs to, so every area is tried with them too.
TESTS_OF_EVERY_ROUTE = ["platform/test_demo_restrictions.py"]

# Where any bug that gets past stops a pull request. Elsewhere only a query that loses its one record does (see blocks).
BLOCKING_AREAS = ("money", "sign-in", "who sees what")
WHAT_STOPS_A_MERGE = "code for money, sign-in or who sees what, or in a query for one record"

# The function that starts the app.
STARTS_THE_APP = ("api/app/main.py", "lifespan")

# Programs that run in a process of their own, where nothing can tell which test ran a line, and the file that starts each.
STARTED_BY = {
    "api/app/storage/document_privacy_worker.py": "api/app/storage/document_privacy.py",
    "api/app/pdf/document_worker.py": "api/app/processes/separate_process.py",
    "api/app/pdf_accessibility/repair_worker.py": "api/app/pdf_accessibility/remediate.py",
    "api/app/processes/picture_worker.py": "api/app/processes/picture_process.py",
}


# ------------------------------------------------------------------ working out the bugs


@dataclass(frozen=True)
class Bug:
    path: str  # from the top of the repository
    line: int
    what: str  # what was changed, in plain words
    start: int  # the bytes replaced
    end: int
    new: str
    lines: range  # the statement it is in, to find the tests that ran it
    key: str = ""  # stays the same while the function around it does not change
    any_record: bool = False  # the query no longer asks for the one record it was given

    def applied(self, source: bytes) -> bytes:
        return source[: self.start] + self.new.encode() + source[self.end :]


_FLIPS: dict[type, tuple[str, str]] = {
    ast.Lt: ("<", "<="), ast.LtE: ("<=", "<"), ast.Gt: (">", ">="), ast.GtE: (">=", ">"), ast.Eq: ("==", "!="),
    ast.NotEq: ("!=", "=="), ast.Is: ("is", "is not"), ast.IsNot: ("is not", "is"), ast.In: ("in", "not in"), ast.NotIn: ("not in", "in"),
}
_LOOKS_LIKE_SQL = re.compile(r"\b(SELECT\b.*\bFROM|UPDATE\b.*\bSET|DELETE FROM|INSERT INTO)\b|^\s*(WHERE|AND)\s", re.DOTALL)
_SQL_CONDITION = re.compile(
    r"\b(?:WHERE|AND)\s+(.+?)(?=\s+(?:AND|OR|ORDER BY|GROUP BY|LIMIT|RETURNING|FOR UPDATE|FOR SHARE|UNION|ON CONFLICT|THEN)\b|;|\s*$)"
)
_WHOLE_CONDITION = re.compile(r"(<>|<=|>=|=|<|>|\bIS\b|\bIN\b|\bLIKE\b|\bILIKE\b)\s*[^\s<>=].*$|^(NOT )?\w[\w.]*$")
# Not with now(): no test, and no person, meets that very microsecond.
_SQL_BOUNDARY = re.compile(r"(?<=\s)(<=|>=|<|>)(?=\s(?!now\(\)))")
# What names one record: without it, the query reads or changes everybody's.
_ONE_RECORD = re.compile(r"^(\w+\.)?(id|\w+_id|token_hash) = %(\(\w+\))?s$")
_ONLY_ROW = re.compile(r"^(\w+\.)?id = 1$")  # a table with a single row, so the condition never matters
_A_CHECK = re.compile(r"^_?(check|enforce|ensure|forget|refuse|require|validate|verify)_")  # the name of a function that refuses, or counts tries
_NAMES_A_LIMIT = re.compile(r"^_?[A-Z][A-Z0-9_]*$")


class _Finder(ast.NodeVisitor):
    def __init__(self, path: str, source: bytes):
        self.path, self.source, self.found = path, source, []
        starts, at = [0], 0
        for line in source.splitlines(keepends=True):
            at += len(line)
            starts.append(at)
        self._starts = starts
        self._function = ""
        self._lines = range(0)

    def _at(self, line: int, column: int) -> int:
        return self._starts[line - 1] + column

    def _span(self, node) -> tuple[int, int]:
        return self._at(node.lineno, node.col_offset), self._at(node.end_lineno, node.end_col_offset)

    def _add(self, line: int, what: str, start: int, end: int, new: str, *, any_record: bool = False) -> None:
        self.found.append(Bug(self.path, line, what, start, end, new, self._lines, self._function, any_record))

    def _text(self, node) -> str:
        start, end = self._span(node)
        text = " ".join(self.source[start:end].decode().split())
        return text if len(text) <= 120 else f"{text[:117]}…"

    def visit(self, node):
        if isinstance(node, ast.stmt):
            before = self._lines
            body = getattr(node, "body", None)
            last = body[0].lineno - 1 if isinstance(body, list) and body else node.end_lineno
            self._lines = range(node.lineno, max(last, node.lineno) + 1)
            super().visit(node)
            self._lines = before
        else:
            super().visit(node)

    def _function_def(self, node) -> None:
        before, self._function = self._function, f"{self._function}.{node.name}"
        for statement in node.body:  # not the decorators and defaults: test_route_access.py checks those on every route
            self.visit(statement)
        self._function = before

    visit_FunctionDef = visit_AsyncFunctionDef = _function_def

    def visit_Assert(self, node) -> None:
        """Not a rule of the app."""

    def visit_Expr(self, node) -> None:
        call = node.value
        if isinstance(call, ast.Constant):
            return  # a docstring
        if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and ast.unparse(call.func.value) in ("logger", "logging"):
            return
        if isinstance(call, ast.Call):
            name = getattr(call.func, "attr", "") or getattr(call.func, "id", "")
            if _A_CHECK.match(name):
                self._add(node.lineno, f"removed the call of {name}()", *self._span(call), "None")
        self.generic_visit(node)

    def visit_If(self, node) -> None:
        if isinstance(node.body[-1], ast.Raise | ast.Return) and ast.unparse(node.test) != "TYPE_CHECKING":
            start, end = self._span(node.test)
            ends_with = "refusal" if isinstance(node.body[-1], ast.Raise) else "early return"
            self._add(node.lineno, f"skipped the {ends_with} when {self._text(node.test)}", start, end, "False")
        self.generic_visit(node)

    def visit_Compare(self, node) -> None:
        left = node.left
        for op, right in zip(node.ops, node.comparators, strict=True):
            old, new = _FLIPS[type(op)]
            start, end = self._span(left)[1], self._span(right)[0]
            found = re.search(rb"(?<![\w<>=!])" + rb"\s+".join(old.encode().split()) + rb"(?![\w<>=])", self.source[start:end])
            if found:
                self._add(right.lineno, f"changed “{old}” to “{new}” in {self._text(node)}", start + found.start(), start + found.end(), new)
            left = right
        self.generic_visit(node)

    def visit_BoolOp(self, node) -> None:
        old, new = ("and", "or") if isinstance(node.op, ast.And) else ("or", "and")
        if isinstance(node.op, ast.And):  # “x or default” gives a value more often than it decides something
            start, end = self._span(node.values[0])[1], self._span(node.values[1])[0]
            found = re.search(rb"\band\b", self.source[start:end])
            if found:
                self._add(node.values[1].lineno, f"changed “{old}” to “{new}” in {self._text(node)}", start + found.start(), start + found.end(), new)
        self.generic_visit(node)

    def visit_BinOp(self, node) -> None:
        if isinstance(node.op, ast.Add | ast.Sub) and not any(
            isinstance(part, ast.JoinedStr) or (isinstance(part, ast.Constant) and isinstance(part.value, str))
            for part in (node.left, node.right)
        ):
            old, new = ("+", "-") if isinstance(node.op, ast.Add) else ("-", "+")
            start, end = self._span(node.left)[1], self._span(node.right)[0]
            at = self.source.find(old.encode(), start, end)
            if at >= 0:
                self._add(node.right.lineno, f"changed “{old}” to “{new}” in {self._text(node)}", at, at + 1, new)
        self.generic_visit(node)

    def visit_Assign(self, node) -> None:
        name = node.targets[0].id if isinstance(node.targets[0], ast.Name) else ""
        value = node.value
        if not self._function and _NAMES_A_LIMIT.match(name) and isinstance(value, ast.Constant) and type(value.value) is int:
            self._add(node.lineno, f"doubled {name}, which is {value.value}", *self._span(value), f"({value.value} * 2 + 1)")
        self.generic_visit(node)

    def visit_Attribute(self, node) -> None:
        if node.attr in ("ROUND_HALF_UP", "ROUND_HALF_EVEN"):
            self._rounding(node, node.end_lineno, self._span(node)[1] - len(node.attr))
        self.generic_visit(node)

    def visit_Name(self, node) -> None:
        if node.id == "ROUND_HALF_UP":
            self._rounding(node, node.lineno, self._span(node)[0])

    def _rounding(self, node, line: int, start: int) -> None:
        self._add(line, "rounded down instead of to the nearest", start, self._span(node)[1], "'ROUND_DOWN'" if isinstance(node, ast.Name) else "ROUND_DOWN")

    def visit_Constant(self, node) -> None:
        if isinstance(node.value, str) and _LOOKS_LIKE_SQL.search(node.value):
            self._query(node)

    def visit_JoinedStr(self, node) -> None:
        if _LOOKS_LIKE_SQL.search("".join(p.value if isinstance(p, ast.Constant) else "x" for p in node.values)):
            self._query(node)

    def _query(self, node) -> None:
        """Bugs in the text of a query. Each piece of a string split over several lines is read by itself."""
        start, end = self._span(node)
        for line, at, text in _string_pieces(self.source[start:end]):
            at += start
            line += node.lineno - 1
            for found in _SQL_CONDITION.finditer(text):
                condition = found[1]
                if (
                    condition.count("(") != condition.count(")") or "BETWEEN" in text[: found.end()] or "{" in condition
                    or not _WHOLE_CONDITION.search(condition) or _ONLY_ROW.match(condition)
                ):
                    continue
                # “OR TRUE” keeps the query's parameters, so it still runs.
                self._add(line, f"dropped the condition “{condition}” from the query", at + len(text[: found.start(1)].encode()),
                          at + len(text[: found.end(1)].encode()), f"({condition} OR TRUE)", any_record=bool(_ONE_RECORD.match(condition)))
            for found in _SQL_BOUNDARY.finditer(text):
                new = {"<": "<=", "<=": "<", ">": ">=", ">=": ">"}[found[1]]
                near = " ".join(text[max(0, found.start() - 40) : found.end() + 25].split())
                self._add(line, f"changed “{found[1]}” to “{new}” in the query “{near}”", at + len(text[: found.start()].encode()),
                          at + len(text[: found.end()].encode()), new)


def _string_pieces(source: bytes) -> Iterator[tuple[int, int, str]]:
    """Each piece of string text in an expression: its line, where it starts in bytes, and the text."""
    wrapped = b"(" + source + b")"  # so that a string over several lines is one expression
    lines = wrapped.splitlines(keepends=True)
    for token in tokenize.tokenize(io.BytesIO(wrapped).readline):
        name = tokenize.tok_name[token.type]
        if name not in ("STRING", "FSTRING_MIDDLE") or "\\" in token.string:
            continue
        row, column = token.start
        offset = sum(map(len, lines[: row - 1])) + len(lines[row - 1].decode()[:column].encode()) - 1
        text = token.string
        if name == "STRING":
            opening = re.match(r"[a-zA-Z]*(\"\"\"|'''|\"|')", text)
            if not opening:
                continue
            offset += opening.end()
            text = text[opening.end() : -len(opening[1])]
        for number, one in enumerate(text.split("\n")):
            size = len(one.encode())
            if source[offset : offset + size] == one.encode():  # not so after a doubled brace in an f-string
                yield row + number, offset, one
            offset += size + 1


def bugs_in(path: str, source: bytes) -> list[Bug]:
    """Every bug this can plant in one file, each of which leaves it readable as Python."""
    finder = _Finder(path, source)
    finder.visit(ast.parse(source))
    seen: Counter[str] = Counter()
    bugs = []
    for bug in finder.found:
        try:
            ast.parse(bug.applied(source))
        except SyntaxError:
            continue
        name = f"{bug.path}{bug.key}|{bug.what}"
        seen[name] += 1
        bugs.append(Bug(**{**bug.__dict__, "key": f"{name}|{seen[name]}"}))
    return bugs


def _hash(text: str) -> int:
    return zlib.crc32(text.encode())


def this_week() -> int:
    return (datetime.now(UTC).date().toordinal() - 1) // 7


def choose(bugs: list[Bug], week: int | None) -> list[Bug]:
    """This week's bugs, or all of them, taking one from each file in turn so that running out of time skips no file."""
    cycle = 0 if week is None else week // WEEKS_IN_CYCLE
    if week is not None:
        bugs = [b for b in bugs if _hash(b.key) % WEEKS_IN_CYCLE == week % WEEKS_IN_CYCLE]
    by_file: dict[str, list[Bug]] = defaultdict(list)
    # A different order in each cycle: what the time did not reach comes earlier in another.
    for bug in sorted(bugs, key=lambda b: _hash(f"{cycle}|{b.key}")):
        by_file[bug.path].append(bug)
    turns = [(place / len(of_file), place, bug) for of_file in by_file.values() for place, bug in enumerate(of_file)]
    return [bug for *_, bug in sorted(turns, key=lambda t: (t[1] > 0, t[0], t[2].path))]


# ------------------------------------------------------------------ only what a change touches


_HUNK = re.compile(r"^@@ -\S+ \+(\d+)(?:,(\d+))? @@")
_MARK = re.compile(r"#\s*harmless\b\s*(?::(.*))?$")


def _git(root: Path, *arguments: str) -> str:
    done = subprocess.run(["git", "-c", "core.quotePath=false", *arguments], cwd=root, capture_output=True, text=True)
    if done.returncode:
        raise SystemExit(f"git {' '.join(arguments)} failed: {done.stderr.strip()}")
    return done.stdout


def changed_lines(base: str, root: Path = ROOT) -> dict[str, set[int]]:
    """The lines of each Python file under api/app that were added or changed since this work left ``base``."""
    start = _git(root, "merge-base", base, "HEAD").strip()
    said = _git(root, "diff", "--unified=0", "--find-renames", "--no-color", "--no-ext-diff", "--src-prefix=a/",
                "--dst-prefix=b/", start, "--", "api/app")
    changed: dict[str, set[int]] = defaultdict(set)
    path, in_header = "", False
    for line in said.splitlines():
        if line.startswith("diff --git "):
            path, in_header = "", True
        elif in_header and line.startswith("+++ b/"):
            path = line[6:].rstrip("\t")
        elif found := _HUNK.match(line):
            in_header = False
            first, count = int(found[1]), int(found[2] or 1)
            if path.endswith(".py"):
                changed[path].update(range(first, first + count))
    return {path: lines for path, lines in changed.items() if lines}


def _marks(source: bytes) -> dict[int, tuple[str, bool]]:
    """Each ``# harmless:`` comment: its line, its reason, and whether it has the line to itself."""
    marks = {}
    for token in tokenize.tokenize(io.BytesIO(source).readline):
        if token.type == tokenize.COMMENT and (found := _MARK.search(token.string)):
            marks[token.start[0]] = ((found[1] or "").strip(), not token.line[: token.start[1]].strip())
    return marks


def _replaced_lines(bug: Bug, source: bytes) -> range:
    first = source.count(b"\n", 0, bug.start) + 1
    return range(first, first + source.count(b"\n", bug.start, bug.end) + 1)


def _mark_of(bug: Bug, source: bytes, marks: dict[int, tuple[str, bool]]) -> str | None:
    """The reason this bug is marked harmless ("" when none is given), or None when it is not marked.

    The mark is on a line the bug changes, or in the comments just above that line or above its statement.
    """
    text = source.split(b"\n")
    replaced = _replaced_lines(bug, source)
    found = [marks[line][0] for line in replaced if line in marks]
    for line in {replaced.start, bug.lines.start}:
        above = line - 1
        while above > 0 and text[above - 1].lstrip().startswith(b"#"):
            if above in marks and marks[above][1]:
                found.append(marks[above][0])
            above -= 1
    return max(found, key=len) if found else None


@dataclass
class Changes:
    """What a change gives to try, and what its author marked as making no difference."""
    bugs: list[Bug]
    harmless: list[tuple[Bug, str]] = field(default_factory=list)
    unexplained: list[Bug] = field(default_factory=list)  # marked without a reason, so still tried


def changed_bugs(base: str, root: Path = ROOT) -> Changes:
    changes = Changes([])
    for path, lines in sorted(changed_lines(base, root).items()):
        source = (root / path).read_bytes()
        marks = _marks(source)
        for bug in bugs_in(path, source):
            if lines.isdisjoint(_replaced_lines(bug, source)):
                continue
            reason = _mark_of(bug, source, marks)
            if reason:
                changes.harmless.append((bug, reason))
                continue
            if reason is not None:
                changes.unexplained.append(bug)
            changes.bugs.append(bug)
    # Those that can stop the merge come first, so that time runs out on the others.
    changes.bugs = sorted(choose(changes.bugs, None), key=lambda bug: not blocks(bug))
    return changes


def share_of(changes: Changes, share: str) -> Changes:
    """The bugs of one of several jobs, as "2/3". What was marked harmless is listed by the first."""
    number, of = (int(part) for part in share.split("/"))
    return Changes(changes.bugs[number - 1::of], *((changes.harmless, changes.unexplained) if number == 1 else ()))


def closeness(changed_tests: set[str]) -> Callable[[Bug, str], int]:
    """Which tests to try first: those the change touches, then those named for the same part of the app.

    Of those it touches too, the ones named for the same part come first: a big change touches more than there is time for.
    """
    def rank(bug: Bug, test: str) -> int:
        file = test.partition("::")[0]
        parts = set(Path(bug.path).with_suffix("").parts[2:]) - {"modules", "__init__", "routes", "queries"}
        words = {word for part in parts for word in part.split("_") if len(word) > 3} | parts
        named = set(re.split(r"[/_.]", file))
        return (0 if file in changed_tests else 2) + (0 if words & named else 1)
    return rank


# ------------------------------------------------------------------ constants


@cache
def _parsed(file: Path) -> tuple[str, ast.Module]:
    source = file.read_text(encoding="utf-8")
    return source, ast.parse(source)


def _constants(module: ast.Module) -> Iterator[tuple[str, range]]:
    """The name and the lines of each value that a file sets as it is imported."""
    for node in module.body:
        for target in node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else []:
            if isinstance(target, ast.Name):
                yield target.id, range(node.lineno, (node.end_lineno or node.lineno) + 1)


def _lines_naming(name: str, module: ast.Module) -> Iterator[range]:
    """The statements that use this name, without the blocks inside them."""
    for node in ast.walk(module):
        if not isinstance(node, ast.stmt):
            continue
        own: list[ast.AST] = [child for child in ast.iter_child_nodes(node) if not isinstance(child, ast.stmt)]
        named = any((isinstance(n, ast.Name) and n.id == name) or (isinstance(n, ast.Attribute) and n.attr == name) for child in own for n in ast.walk(child))
        if named:
            inside = [child.lineno for child in ast.iter_child_nodes(node) if isinstance(child, ast.stmt)]
            yield range(node.lineno, min(inside) if inside else (node.end_lineno or node.lineno) + 1)


@cache
def uses_of(bug: Bug, root: Path = ROOT) -> dict[str, set[int]]:
    """The lines that use the constant a bug is in, by file. Nothing for a bug anywhere else.

    The constant itself is set while the app is imported, so what ran its line says nothing about which tests need it.
    A constant made from it is followed to its own uses.
    """
    uses: dict[str, set[int]] = defaultdict(set)
    if not (root / bug.path).is_file():
        return uses
    waiting = [(bug.path, name) for name, lines in _constants(_parsed(root / bug.path)[1]) if bug.line in lines]
    seen = set(waiting)
    while waiting:
        path, name = waiting.pop()
        files = [root / path] if name.startswith("_") else sorted((root / "api/app").rglob("*.py"))
        for file in files:
            source, module = _parsed(file)
            if name not in source:
                continue
            where = file.relative_to(root).as_posix()
            constants = list(_constants(module))
            for lines in _lines_naming(name, module):
                made = [(where, other) for other, its_lines in constants if lines.start in its_lines]
                if made:
                    waiting += [found for found in made if found not in seen]
                    seen.update(made)
                else:
                    uses[where].update(lines)
    return uses


# ------------------------------------------------------------------ inside pytest (loaded with -p plant_bugs)

_reports: dict[str, dict] = {}


def pytest_collection_modifyitems(items):
    """Keep the chosen tests, in the chosen order."""
    chosen = os.environ.get("PLANT_BUGS_TESTS")
    if chosen:
        order = {name: place for place, name in enumerate(json.loads(Path(chosen).read_text()))}
        items[:] = sorted((i for i in items if i.nodeid in order), key=lambda i: order[i.nodeid])


def pytest_runtest_logreport(report):
    seen = _reports.setdefault(report.nodeid, {"seconds": 0.0, "failed": "", "text": ""})
    seen["seconds"] += report.duration
    if report.failed and not seen["failed"]:
        seen["failed"], seen["text"] = report.when, str(report.longrepr)[-20_000:]


def pytest_sessionfinish(session):
    if os.environ.get("PLANT_BUGS_RESULT") and not hasattr(session.config, "workerinput"):
        Path(os.environ["PLANT_BUGS_RESULT"]).write_text(json.dumps(_reports))


# ------------------------------------------------------------------ running the tests

NOTICED, MISSED, NOT_RUN, BROKE = "noticed", "missed", "not run", "broke"
UNSETTLED = "not settled"  # for a change: the tests that might have noticed were not all tried
# The app never started, or PostgreSQL could not read the query: nothing was learned about the tests.
_NEVER_STARTED = re.compile(r"conftest\.py:\d+: in (api_app|api_client|_baseline|_modules)\b")
_UNREADABLE_QUERY = re.compile(
    r"psycopg\.errors\.(SyntaxError|UndefinedFunction|UndefinedColumn|IndeterminateDatatype|DatatypeMismatch|AmbiguousColumn)")


@dataclass
class Result:
    bug: Bug
    verdict: str
    detail: str = ""
    left_out: int = 0  # tests that run the line themselves but were too slow to try


def _any_order(bug: Bug, test: str) -> int:  # noqa: ARG001 - the weekly run goes by time alone
    return 0


@dataclass
class Tests:
    """What the tests do before anything is changed."""
    seconds: dict[str, float]
    failing: list[str]
    by_line: dict[str, dict[int, set[str]]] = field(default_factory=dict)
    most_seconds: float = MOST_TEST_SECONDS
    rank: Callable[[Bug, str], int] = _any_order

    def contexts(self, bug: Bug) -> set[str]:
        """What ran this statement, as coverage names it.

        For a program in its own process, what ran the file that starts it. For a constant, what ran the lines that use it.
        """
        using = {c for path, lines in uses_of(bug).items() for line in lines for c in self.by_line.get(path, {}).get(line, ()) if c.strip("|")}
        if using:
            return using
        ran = self.by_line.get(bug.path, {})
        starter = self.by_line.get(STARTED_BY.get(bug.path, ""), {})
        started = {c for found in starter.values() for c in found if c.endswith("|run")}
        return started.union(*(ran.get(line, set()) for line in bug.lines))

    def that_ran(self, bug: Bug) -> set[str]:
        """The tests that ran this statement themselves, not only while a fixture prepared them."""
        return {c.rpartition("|")[0] for c in self.contexts(bug) if c.endswith("|run")}

    def for_bug(self, bug: Bug) -> list[str]:
        """The tests that ran this statement, closest and then quickest first, and then those whose fixtures ran it.

        All tests if it only ran while the app started.
        """
        contexts = self.contexts(bug)
        ran = self.that_ran(bug)
        names = ran | {c.rpartition("|")[0] for c in contexts if c.endswith("|setup")}
        if contexts and not names:
            names = set(self.seconds)
        return sorted(names & set(self.seconds), key=lambda n: (n not in ran, self.rank(bug, n), self.seconds[n], n))

    def that_fit(self, names: list[str]) -> list[str]:
        """Those there is time for, and always the first. A slow one is passed over, so that it does not keep out quicker ones after it."""
        chosen, left = names[:1], self.most_seconds - sum(self.seconds[n] for n in names[:1])
        for name in names[1:]:
            if self.seconds[name] <= left:
                chosen.append(name)
                left -= self.seconds[name]
        return chosen


def _pytest(tree: Path, arguments: list[str], result: Path, *, timeout: float | None = None, **env: str) -> tuple[int | None, dict, str]:
    """Run pytest in a copy. Gives its exit code (None when it was stopped), what each test did, and its last words."""
    result.unlink(missing_ok=True)
    process = subprocess.Popen(
        [sys.executable, "-m", "pytest", "-q", "--no-header", "--tb=short", "-p", "plant_bugs", "-p", "no:cacheprovider", *arguments],
        cwd=tree, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True,
        env={**os.environ, "PYTHONPATH": str(tree / "scripts"), "PLANT_BUGS_RESULT": str(result), "PYTHONDONTWRITEBYTECODE": "1", **env},
    )
    try:
        said, _ = process.communicate(timeout=timeout)
        code: int | None = process.returncode
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        said, _ = process.communicate()
        code = None
    return code, json.loads(result.read_text()) if result.exists() else {}, said[-3000:]


def _copy(root: Path, to: Path) -> Path:
    shutil.copytree(root, to, symlinks=True, ignore=shutil.ignore_patterns(".git", "node_modules", "__pycache__", ".*_cache", "test-results"))
    return to


def try_unchanged(tree: Path, work: Path, paths: list[str], processes: int) -> Tests:
    """Run the area's tests on the app as it is, noting how long each takes and which lines it runs."""
    from coverage import CoverageData

    data = work / "coverage"
    # The newer way of measuring cannot tell which test ran a line.
    code, reports, said = _pytest(
        tree, [*paths, "-n", str(processes), "--cov=api/app", "--cov-context=test", "--cov-report=", "--cov-fail-under=0"],
        work / "unchanged.json", COVERAGE_FILE=str(data), COVERAGE_CORE="ctrace")
    if code not in (0, 1) or not reports:
        raise SystemExit(f"The tests did not run on the unchanged app:\n{said}")
    measured = CoverageData(basename=str(data))
    measured.read()
    tests = Tests({n: r["seconds"] for n, r in reports.items() if not r["failed"]}, sorted(n for n, r in reports.items() if r["failed"]))
    for file in measured.measured_files():
        try:
            name = Path(file).resolve().relative_to(tree.resolve()).as_posix()
        except ValueError:
            continue
        tests.by_line[name] = {line: set(found) for line, found in measured.contexts_by_lineno(file).items()}
    forget_who_started_the_app(tests.by_line, (tree / STARTS_THE_APP[0]).read_text(encoding="utf-8"))
    return tests


def forget_who_started_the_app(by_line: dict[str, dict[int, set[str]]], source: str) -> None:
    """The app starts in the fixtures of the first test that needs it. What it runs then says nothing about that test."""
    path, function = STARTS_THE_APP
    body = next(n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef) and n.name == function).body
    lines = by_line.get(path, {})
    first = {c for n in range(body[0].lineno, body[-1].lineno + 1) for c in lines.get(n, ()) if c.endswith("|setup")}
    for found in (found for ran in by_line.values() for found in ran.values() if found & first):
        found -= first
        found.add("")


def try_bug(bug: Bug, tree: Path, work: Path, tests: Tests, database: str) -> Result:
    names = tests.for_bug(bug)
    if not names:
        return Result(bug, NOT_RUN)
    chosen = tests.that_fit(names)
    # Fixtures such as a sign-in run some lines for nearly every test, so those are tried only as far as time allows.
    left_out = len(tests.that_ran(bug) & set(names) - set(chosen))
    selected = work / f"{database}.tests.json"
    selected.write_text(json.dumps(chosen))
    file = tree / bug.path
    source = file.read_bytes()
    file.write_bytes(bug.applied(source))
    try:
        code, reports, said = _pytest(
            tree, ["-x", "-p", "no:randomly", *sorted({n.partition("::")[0] for n in chosen})], work / f"{database}.result.json",
            timeout=60 + 4 * tests.most_seconds, POSTGRES_DB=database, PLANT_BUGS_TESTS=str(selected))
    finally:
        file.write_bytes(source)
    if code is None:
        return Result(bug, NOTICED, "the tests never finished")
    if code == 0:
        return Result(bug, MISSED, f"{len(chosen)} tests ran this line and passed" + (f"; {left_out} slower ones were not tried" if left_out else ""),
                      left_out)
    failed = next(((n, r) for n, r in reports.items() if r["failed"]), None)
    if failed is None or (failed[1]["failed"] == "setup" and _NEVER_STARTED.search(failed[1]["text"])):
        return Result(bug, BROKE, "the app did not start" if failed else f"the tests could not be read: {said.strip().splitlines()[-1:]}")
    if _UNREADABLE_QUERY.search(failed[1]["text"]):
        return Result(bug, BROKE, "the query was no longer valid")
    return Result(bug, NOTICED, failed[0])


def run(bugs: list[Bug], paths: list[str], processes: int, minutes: float, measured: Tests | None = None) -> tuple[Tests, list[Result]]:
    """Try the bugs in this order. Without ``measured``, first run the tests in ``paths`` on the unchanged app."""
    sys.path[:0] = [str(ROOT), str(ROOT / "api")]
    from tests.support.database import create_worker_database

    stop_at = time.monotonic() + minutes * 60
    results: list[Result] = []
    waiting: queue.SimpleQueue[Bug] = queue.SimpleQueue()
    for bug in bugs:
        waiting.put(bug)
    with tempfile.TemporaryDirectory(prefix="planted-bugs-") as made:
        work = Path(made)
        trees = [_copy(ROOT, work / f"copy{n}") for n in range(processes)]
        tests = measured or try_unchanged(trees[0], work, paths, processes)
        print(f"{len(tests.seconds)} tests pass on the unchanged app. Trying up to {len(bugs)} bugs.", flush=True)

        def work_through(number: int) -> None:
            while time.monotonic() < stop_at:
                try:
                    bug = waiting.get_nowait()
                except queue.Empty:
                    return
                database = create_worker_database(f"bug{number}")
                result = try_bug(bug, trees[number], work, tests, database)
                results.append(result)
                print(f"{result.verdict:8} {bug.path}:{bug.line} {bug.what}  [{result.detail}]", flush=True)

        with ThreadPoolExecutor(processes) as threads:
            for worker in [threads.submit(work_through, n) for n in range(processes)]:
                worker.result()
    return tests, results


# ------------------------------------------------------------------ saying what was found


def _listed(results: list[Result]) -> list[str]:
    lines = []
    for result in sorted(results, key=lambda r: (r.bug.path, r.bug.line)):
        detail = f"<br/>{html.escape(result.detail)}" if result.detail else ""
        lines.append(f"- **{result.bug.path}, line {result.bug.line}**<br/><code>{html.escape(result.bug.what)}</code>{detail}")
    return lines


def report(title: str, tests: Tests, results: list[Result], planned: int) -> str:
    of = {v: [r for r in results if r.verdict == v] for v in (MISSED, NOT_RUN, NOTICED, BROKE)}
    lines = [
        f"## Planted bugs: {title}", "",
        f"**{len(of[MISSED]) + len(of[NOT_RUN])} of {len(results) - len(of[BROKE])} bugs got past the tests.** "
        f"The tests noticed {len(of[NOTICED])}.", "",
    ]
    if planned > len(results):
        lines += [f"Time ran out before {planned - len(results)} more could be tried.", ""]
    if tests.failing:
        lines += [f"{len(tests.failing)} tests fail without any bug, so they were left out:", *(f"- `{name}`" for name in tests.failing), ""]
    if of[MISSED]:
        lines += ["### No test noticed", "", "A few of these may change nothing that anyone could see. For the rest, a test is missing.", "",
                  *_listed(of[MISSED]), ""]
    if of[NOT_RUN]:
        lines += ["### No test of this area runs the line", "", *_listed(of[NOT_RUN]), ""]
    if of[BROKE]:
        lines += ["### Not counted", "", "These broke the app or a query outright, so they say nothing about the tests.", "", *_listed(of[BROKE]), ""]
    if of[NOTICED]:
        lines += ["<details><summary>Noticed</summary>", "", *_listed(of[NOTICED]), "", "</details>", ""]
    return "\n".join(lines)


def saved(area: str, week: int | None, results: list[Result], planned: int) -> dict:
    """What one area of a run hands on to the issue."""
    past = sorted((r for r in results if r.verdict in (MISSED, NOT_RUN)), key=lambda r: (r.bug.path, r.bug.line))
    return {
        "area": area, "week": week, "tried": sum(r.verdict != BROKE for r in results), "untried": planned - len(results),
        "past": [{"path": r.bug.path, "line": r.bug.line, "what": r.bug.what, "run": r.verdict == MISSED} for r in past],
    }


def _code(text: str) -> str:
    """Text from the code as a code span, where GitHub reads no markdown and mentions nobody."""
    text = " ".join(text.split())
    fence = "`" * (max(map(len, re.findall("`+", text)), default=0) + 1)
    space = " " if text.startswith("`") or text.endswith("`") else ""
    return f"{fence}{space}{text}{space}{fence}"


def issue_body(areas: dict[str, dict], run_url: str) -> str:
    """The issue for one run, from what each area saved. An area of ``AREAS`` that saved nothing did not finish."""
    lines = [f"The tests let these planted bugs past. [The run]({run_url}) has each area's full summary.", ""]
    unfinished = [area for area in AREAS if area not in areas]
    if unfinished:
        lines += [f"**Did not finish: {', '.join(unfinished)}.** Nothing is known about what got past there.", ""]
    for area, found in ((area, areas[area]) for area in AREAS if area in areas):
        untried = f" Time ran out before {found['untried']} more could be tried." if found["untried"] else ""
        lines.append(f"- {area}: {len(found['past'])} of {found['tried']} got past.{untried}")
    lines += ["", "See “Planted bugs” in tests/README.md for what to do with them."]
    listed = []
    for area in AREAS:
        past = areas.get(area, {}).get("past", [])
        if past:
            listed.append(f"\n### {area}\n")
        for bug in past:
            unrun = "" if bug["run"] else " (no test of this area runs the line)"
            listed.append(f"- {_code(bug['path'])}, line {bug['line']}: {_code(bug['what'])}{unrun}")
    size = len("\n".join(lines))
    room = MOST_ISSUE_CHARACTERS - 200  # for the sentence that says some are left out
    for place, line in enumerate(listed):
        size += len(line) + 1
        if size > room:
            left = sum(rest.startswith("- ") for rest in listed[place:])
            lines += ["", f"{left} more are not listed here, to fit GitHub's limit. The job summaries have them all."]
            break
        lines.append(line)
    return "\n".join(lines) + "\n"


def write_issue(folder: Path, body: Path, week: int, run_url: str) -> str:
    """Write the issue's text from the saved areas. Gives the lines the workflow reads: its title, and whether to open one."""
    areas = {found["area"]: found for found in (json.loads(f.read_text(encoding="utf-8")) for f in sorted(folder.glob("*.json")))}
    week = max((found["week"] for found in areas.values()), default=week)
    body.write_text(issue_body(areas, run_url), encoding="utf-8")
    worth_opening = any(area not in areas or areas[area]["past"] for area in AREAS)
    return f"title=Planted bugs: week {week}\nopen={str(worth_opening).lower()}"


# ------------------------------------------------------------------ checking a change


def save_measured(tests: Tests, paths: set[str], to: Path) -> None:
    """One share of the run on the unchanged app: only the lines of the files that have bugs, and of what starts them."""
    to.parent.mkdir(parents=True, exist_ok=True)
    paths = paths | {STARTED_BY[path] for path in paths if path in STARTED_BY}
    by_line = {path: {line: sorted(found) for line, found in lines.items()} for path, lines in tests.by_line.items() if path in paths}
    to.write_text(json.dumps({"seconds": tests.seconds, "failing": tests.failing, "by_line": by_line}), encoding="utf-8")


def load_measured(folder: Path) -> Tests:
    shares = [json.loads(f.read_text(encoding="utf-8")) for f in sorted(folder.glob("*.json"))]
    if not shares:
        raise SystemExit(f"{folder} has no measured tests")
    tests = Tests({}, [])
    for share in shares:
        tests.seconds.update(share["seconds"])
        tests.failing = sorted({*tests.failing, *share["failing"]})
        for path, lines in share["by_line"].items():
            merged = tests.by_line.setdefault(path, {})
            for line, found in lines.items():
                merged.setdefault(int(line), set()).update(found)
    return tests


def settle(result: Result, tests: Tests) -> Result:
    """Do not say a bug got past when a test that might have noticed it was never tried."""
    if result.verdict not in (MISSED, NOT_RUN):
        return result
    failing = {c.rpartition("|")[0] for c in tests.contexts(result.bug)} & set(tests.failing)
    if failing:
        return Result(result.bug, UNSETTLED, f"a test that runs this line fails without any bug: {min(failing)}")
    if result.left_out:
        return Result(result.bug, UNSETTLED, result.detail, result.left_out)
    return result


def _bug_list(bugs: list[tuple[Bug, str]]) -> list[str]:
    return _listed([Result(bug, "", detail) for bug, detail in bugs])


def changes_report(changes: Changes, tests: Tests | None, results: list[Result]) -> str:
    """The job summary for one pull request. ``tests`` is None when there was nothing to try."""
    of = {v: [r for r in results if r.verdict == v] for v in (MISSED, NOT_RUN, NOTICED, BROKE, UNSETTLED)}
    tried = {r.bug.key for r in results}
    untried = [(bug, "") for bug in changes.bugs if bug.key not in tried] if tests else []
    got_past = of[MISSED] + of[NOT_RUN]
    past, stopping = len(got_past), sum(blocks(r.bug) for r in got_past)
    must_try = [found for found in untried if blocks(found[0])]
    lines = ["## Planted bugs in the lines this change touches", ""]
    if not changes.bugs:
        lines += ["**Passed.** The changed lines under api/app give nothing to try.", ""]
    else:
        verdict = "**Passed. No bug got past the tests.**"
        if past:
            verdict = f"**{'Failed' if stopping else 'Passed'}. {past} of {len(changes.bugs)} bugs got past the tests.** "
            verdict += f"In {WHAT_STOPS_A_MERGE}, which fails the check: {stopping}."
        if must_try:
            verdict = verdict.replace("**Passed.", "**Failed.", 1) + (
                f" **Time ran out before {len(must_try)} in {WHAT_STOPS_A_MERGE}, could be tried.** "
                "Split the pull request into smaller ones.")
        lines += [verdict, "", f"Noticed: {len(of[NOTICED])}. Not settled: {len(of[UNSETTLED])}. Not tried: {len(untried)}. "
                  f"Broke the app: {len(of[BROKE])}.", ""]
    if past:
        lines += ["For each, add a test that fails with the change. If the change makes no difference that anyone could see, "
                  "say why in a comment on the line: <code># harmless: the reason</code>.", ""]
    if tests and tests.failing:
        lines += [f"### {len(tests.failing)} tests fail without any bug", "",
                  "Fix these first. A bug that only they could have noticed is listed as not settled.", "",
                  *(f"- <code>{html.escape(name)}</code>" for name in tests.failing), ""]
    for heading, listed in (
        ("No test noticed", _listed(of[MISSED])),
        ("No test runs the line", _listed(of[NOT_RUN])),
        ("Not settled, which does not fail the check", _listed(of[UNSETTLED])),
        ("Not tried because time ran out, which fails the check", _bug_list(must_try)),
        ("Not tried because time ran out, which does not fail the check", _bug_list([u for u in untried if u not in must_try])),
        ("Marked harmless, so not tried", _bug_list(changes.harmless)),
        ("Marked harmless without a reason, so tried all the same", _bug_list([(b, "") for b in changes.unexplained])),
        ("Not counted: these broke the app or a query outright", _listed(of[BROKE])),
    ):
        if listed:
            lines += [f"### {heading}", "", *listed, ""]
    if of[NOTICED]:
        lines += ["<details><summary>Noticed</summary>", "", *_listed(of[NOTICED]), "", "</details>", ""]
    return "\n".join(lines)


def _command_text(text: str) -> str:
    """Text for a workflow command, which ends at a line break."""
    return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def _write_summary(text: str) -> None:
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
            summary.write(text + "\n")


def _show(changes: Changes) -> None:
    for bug in changes.bugs:
        print(f"{bug.path}:{bug.line} {bug.what}")
    for bug, reason in changes.harmless:
        print(f"{bug.path}:{bug.line} {bug.what}  [harmless: {reason}]")
    print(f"{len(changes.bugs)} bugs")


def _plan(changes: Changes) -> None:
    """Tell the workflow whether there is anything to try, and sum up right away when there is not."""
    print(f"{len(changes.bugs)} bugs to try, {len(changes.harmless)} marked harmless")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
            output.write(f"bugs={len(changes.bugs)}\nblocking={sum(blocks(bug) for bug in changes.bugs)}\n")
    if not changes.bugs:
        _write_summary(changes_report(changes, None, []))


def _measure(changes: Changes, to: Path, processes: int) -> None:
    with tempfile.TemporaryDirectory(prefix="planted-bugs-") as made:
        work = Path(made)
        tests = try_unchanged(_copy(ROOT, work / "unchanged"), work, [], processes)
    save_measured(tests, {path for bug in changes.bugs for path in (bug.path, *uses_of(bug))}, to)
    print(f"{len(tests.seconds)} tests pass and {len(tests.failing)} fail on the unchanged app")


def _try_changes(changes: Changes, base: str, folder: Path | None, processes: int, minutes: float) -> int:
    """Plant the bugs of a change. Gives the exit code: 1 when one got past where that stops a merge."""
    if not changes.bugs:
        _write_summary(changes_report(changes, None, []))
        return 0
    measured = load_measured(folder) if folder else None
    if measured:
        start = _git(ROOT, "merge-base", base, "HEAD").strip()
        measured.most_seconds = MOST_TEST_SECONDS_FOR_A_CHANGE
        measured.rank = closeness(set(_git(ROOT, "diff", "--name-only", start, "--", "tests").splitlines()))
    tests, results = run(changes.bugs, [], processes, minutes, measured)
    results = [settle(result, tests) for result in results]
    _write_summary(changes_report(changes, tests, results))
    past = [r for r in results if r.verdict in (MISSED, NOT_RUN)]
    for result in past:
        said = "No test noticed this" if result.verdict == MISSED else "No test runs this line"
        level = "error" if blocks(result.bug) else "warning"
        print(f"::{level} file={result.bug.path},line={result.bug.line},title=Planted bug got past::{said}: {_command_text(result.bug.what)}")
    tried = {r.bug.key for r in results}
    untried = [bug for bug in changes.bugs if blocks(bug) and bug.key not in tried]
    if untried:
        print(f"::error title=Planted bugs not tried::Time ran out before {len(untried)} in {WHAT_STOPS_A_MERGE}, "
              "could be tried. Split the pull request into smaller ones.")
    return 1 if untried or any(blocks(r.bug) for r in past) else 0


def check_changes(given: argparse.Namespace) -> int:
    """Everything ``--changed-since`` does. Gives the exit code."""
    changes = changed_bugs(given.changed_since)
    if given.list:
        _show(changes)
    elif given.plan:
        _plan(changes)
    elif given.measure:
        _measure(changes, given.measure, given.processes)
    else:
        return _try_changes(share_of(changes, os.environ.get("PLANT_SHARE", "1/1")), given.changed_since, given.measured, given.processes, given.minutes)
    return 0


def blocks(bug: Bug) -> bool:
    """Whether this bug stops the merge of a pull request when it gets past."""
    if bug.any_record:  # wherever it is, it changes or shows somebody else's record
        return True
    targets = [f"api/app/{target}" for area in BLOCKING_AREAS for target in AREAS[area][0]]
    return any(bug.path == target or bug.path.startswith(f"{target}/") for target in targets)


def tests_of(area: str) -> list[str]:
    """The files and folders with the tests that should notice."""
    return [f"tests/{test}" for test in dict.fromkeys([*AREAS[area][1], *TESTS_OF_EVERY_ROUTE])]


def area_files(area: str) -> list[str]:
    found: list[str] = []
    # A file named by itself in another area belongs to that one, whose tests check it.
    elsewhere = {ROOT / "api/app" / target for other in AREAS if other != area for target in AREAS[other][0]}
    for target in AREAS[area][0]:
        path = ROOT / "api/app" / target
        files = sorted(path.rglob("*.py")) if path.is_dir() else [path]
        # Tables and sample rows are checked by the upgrade tests; request models by test_input_sizes.py.
        found += [f.relative_to(ROOT).as_posix() for f in files if f not in elsewhere and f.name not in ("schema.py", "migrations.py", "models.py", "sample.py")]
    return found


def _say(given: argparse.Namespace, area: str, week: int | None, tests: Tests, results: list[Result], planned: int) -> None:
    """Print what was found, and leave it where the workflow reads it."""
    text = report(given.file or f"{area}, week {week}", tests, results, planned)
    print(text)
    if given.save:
        given.save.parent.mkdir(parents=True, exist_ok=True)
        given.save.write_text(json.dumps(saved(area, week, results, planned)), encoding="utf-8")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
            summary.write(text)
        missed = sum(r.verdict in (MISSED, NOT_RUN) for r in results)
        if missed:
            print(f"::warning title=Planted bugs ({area})::{missed} bugs got past the tests. The job summary lists them.")


def _options() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--area", choices=AREAS, help="which part of the app; not needed with --file")
    parser.add_argument("--file", help="plant bugs only in this file, all of them unless --week is given")
    parser.add_argument("--only", metavar="TEXT", help="plant only the bugs whose description has this text, such as “dropped the condition”")
    parser.add_argument("--tests", nargs="+", help="run these tests instead of the area's")
    parser.add_argument("--week", type=int, help="the week to do, as a number; this week when only --area is given")
    parser.add_argument("--minutes", type=float, default=30, help="start no more bugs after this long, counting the first run of the tests (default 30)")
    parser.add_argument("--processes", type=int, default=2, help="bugs tried at once (default 2)")
    parser.add_argument("--list", action="store_true", help="only show the bugs")
    parser.add_argument("--save", type=Path, help="also write what got past to this file, for --issue")
    parser.add_argument("--issue", type=Path, help="plant nothing: write the issue for the areas saved in this folder")
    parser.add_argument("--body", type=Path, help="where --issue writes the issue's text")
    parser.add_argument("--changed-since", metavar="REF", help="plant bugs only in the lines of api/app changed since REF; fail if one that stops a merge gets past, or is not tried")
    parser.add_argument("--plan", action="store_true", help="with --changed-since: only say how many bugs there are")
    parser.add_argument("--measure", type=Path, help="with --changed-since: only run the tests (the share TEST_SHARD names) and save them here")
    parser.add_argument("--measured", type=Path, help="with --changed-since: use the tests saved in this folder")
    return parser


def _refuse_mixed_options(parser: argparse.ArgumentParser, given: argparse.Namespace) -> None:
    if not given.changed_since:
        parser.error("--plan, --measure and --measured need --changed-since")
    if given.area or given.file or given.only or given.tests or given.week is not None:
        parser.error("--changed-since works out the files and tests itself")


def main() -> None:
    parser = _options()
    given = parser.parse_args()

    if given.issue:
        if not given.body:
            parser.error("--issue needs --body")
        week = given.week if given.week is not None else this_week()
        print(write_issue(given.issue, given.body, week, os.environ.get("RUN_URL", "")))
        return
    if given.changed_since or given.plan or given.measure or given.measured:
        _refuse_mixed_options(parser, given)
        sys.exit(check_changes(given))
    area = given.area
    if given.file:
        area = area or next((a for a in AREAS if given.file in area_files(a)), None)
        if not area and not given.tests:
            parser.error("No area has this file, so say which tests to run with --tests")
    elif not area:
        parser.error("Give --area or --file")
    week = given.week if given.week is not None or given.file else this_week()
    files = [given.file] if given.file else area_files(area)
    bugs = choose([bug for f in files for bug in bugs_in(f, (ROOT / f).read_bytes()) if (given.only or "") in bug.what], week)
    if given.list:
        for bug in bugs:
            print(f"{bug.path}:{bug.line} {bug.what}")
        print(f"{len(bugs)} bugs")
        return
    tests, results = run(bugs, given.tests or tests_of(area), given.processes, given.minutes)
    _say(given, area, week, tests, results, len(bugs))


if __name__ == "__main__":
    main()
