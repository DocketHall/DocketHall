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

"""One list of words for each kind of stored code, on the server, on the screens and in the database."""

import ast
import json
import re

from app.modules.utilities.mailing import _MAIL_STATUSES
from app.words import WORDS
from tests.support.paths import REPO

# Where each list of codes is kept. The words must cover every code that the database allows.
_STORED_IN = {
    "municipal_bills_bill_type": "bill_type",
    "municipal_bills_payment_status": "bill_status",
    "municipal_bills_dispute_status": "dispute_status",
    "permits_payment_status": "payment_status",
    "permit_fee_entries_status": "payment_status",
    "facility_reservations_payment_status": "payment_status",
    "program_registrations_payment_status": "payment_status",
    "spot_orders_payment_status": "payment_status",
    "city_notices_category": "notice_category",
    "city_form_submissions_status": "form_response_status",
    "complaints_status": "complaint_status",
    "complaints_enforcement_stage": "enforcement_stage",
    "complaints_intake_channel": "intake_channel",
    "complaint_documents_doc_category": "complaint_document",
    "complaint_reinspections_outcome": "reinspection_outcome",
    "public_works_orders_status": "work_order_status",
    "public_works_orders_priority": "work_order_priority",
    "municipal_assets_status": "asset_status",
    "municipal_assets_condition": "asset_condition",
    "repository_documents_status": "record_status",
    "public_records_requests_status": "records_request_status",
    "facility_reservations_status": "reservation_status",
    "recreation_programs_status": "program_status",
    "program_registrations_status": "registration_status",
    "spot_orders_status": "spot_status",
    "spot_bookings_status": "spot_status",
    "permits_status": "permit_status",
    "permits_as_built_status": "as_built_status",
    "permit_types_as_built_approver_role": "as_built_approver",
    "permit_workflow_steps_status": "review_step_status",
    "permit_inspections_result": "inspection_result",
    "permit_fee_entries_entry_type": "fee_entry",
    "permit_fee_entries_category": "fee_category",
    "property_surveys_survey_type": "survey_type",
    "contractor_licenses_status": "contractor_status",
    "recurring_compliance_programs_status": "compliance_status",
    "recurring_compliance_programs_last_result": "compliance_result",
    "utility_accounts_status": "utility_account_status",
    "agenda_speakers_stance": "speaker_stance",
    "agenda_speakers_status": "speaker_status",
    "agenda_items_todo_status": "todo_status",
    "agenda_public_comments_status": "agenda_comment_status",
    "council_submissions_status": "council_submission_status",
}
_CHECK = re.compile(r"CONSTRAINT (\w+)_allowed\s+CHECK \(\w+ IN \(([^)]*)\)")
# Columns that hold a code and never words.
_CODES = {
    "status", "payment_status", "payment_method", "dispute_status", "bill_type", "item_type", "entry_type", "result", "last_result",
    "outcome", "stance", "enforcement_stage", "doc_kind", "as_built_status", "survey_type", "todo_status", "mail_status",
}


def test_the_screens_have_the_servers_words():
    assert json.loads((REPO / "web/src/core/words.json").read_text(encoding="utf-8")) == WORDS


def test_every_code_the_database_allows_has_words():
    allowed: dict[str, set[str]] = {}
    for path in (REPO / "api/app").rglob("schema.py"):
        for name, codes in _CHECK.findall(path.read_text(encoding="utf-8")):
            allowed.setdefault(name, set()).update(filter(None, re.findall(r"'([^']*)'", codes)))
    missing = {name: allowed[name] - set(WORDS[kind]) for name, kind in _STORED_IN.items()}
    assert not {name: codes for name, codes in missing.items() if codes}


def test_every_status_of_a_mailed_bill_has_words():
    """No list in the database limits these. "sending" is ours; the mail service reports the others."""
    assert set(WORDS["mail_status"]) == {"sending", *_MAIL_STATUSES.values()}


def _column(node: ast.AST) -> str:
    """The column read by ``row["status"]``, ``row.get("status")`` or ``body.status``, else ""."""
    if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant):
        return str(node.slice.value)
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.BoolOp):
        return _column(node.values[0])
    if isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.Constant):
        return str(node.args[0].value)
    return ""


def _raw_codes(source: str) -> list[int]:
    """The lines that write a code for people as it is stored, or make their own words from it."""
    lines = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.FormattedValue) and _column(node.value) in _CODES and isinstance(node.value, ast.Subscript):
            lines.append(node.lineno)
        if (
            isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr in {"title", "upper", "capitalize", "replace"} and _column(node.func.value) in _CODES
        ):
            lines.append(node.lineno)
    return lines


def test_the_check_sees_a_raw_code():
    assert sorted(_raw_codes("""f"It is {row['status']}"\nrow["bill_type"].upper()\n(row["status"] or "").replace("_", " ")""")) == [1, 2, 3]
    assert _raw_codes("""f"It is {in_sentence('permit_status', row['status'])}, {row['title']}\"""") == []


def test_no_server_text_shows_a_stored_code():
    app = REPO / "api/app"
    found = [
        f"{path.relative_to(app)}:{line}" for path in sorted(app.rglob("*.py")) for line in _raw_codes(path.read_text(encoding="utf-8"))
    ]
    assert not found, "Use words_for or in_sentence from app/words.py"


def test_no_menu_types_the_words_again():
    option = re.compile(r"""<option value="(\w+)"[^>]*>([^<{]+)</option>""")
    web = REPO / "web/src"
    found = []
    for path in sorted(web.rglob("*.tsx")):
        typed = {(code, words.strip().lower()) for code, words in option.findall(path.read_text(encoding="utf-8"))}
        # One alone may be a different thing with the same name.
        found += [f"{path.relative_to(web)}: {kind}" for kind, listed in WORDS.items()
                  if len(typed & {(code, words.lower()) for code, words in listed.items()}) > 1]
    assert not found, "Use WordOptions from core/"
