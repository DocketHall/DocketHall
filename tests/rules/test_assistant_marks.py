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

"""What residents write reaches the AI model marked as text to read, not as instructions (``wrap_untrusted``)."""

import ast
import inspect

from app.ai_assistant import all_tools
from app.main import app  # noqa: F401  (adds the modules)

from tests.support.paths import REPO

APP = REPO / "api" / "app"

# Record fields that reading tools pass on without marks, by function. Only staff or DocketHall write them,
# or their format is checked, as for usernames and email addresses of accounts.
WRITTEN_BY_STAFF = {
    "agendas.at_the_usual_time": "meeting_time",
    "agendas.get_agenda_details_tool": "body finalized_at id meeting_date meeting_time minutes_status position status title",
    "agendas.get_document_template_tool": "description doc_kind id name",
    "agendas.list_agendas_tool": "body id meeting_date meeting_time status title",
    "agendas.list_backlog_todos_tool": "assigned_to id target_body target_date todo_status",
    "agendas.list_council_submissions_tool": "id status submitted_username target_date",
    "agendas.list_document_templates_tool": "description doc_kind id name",
    "agendas.search_decisions_tool": "agenda_id agenda_title body follow_ups meeting_date target_date todo_status",
    "agendas.search_agendas_tool": "body id meeting_date page status title",
    "ai_assistant.list_action_items": "badge created_at route severity",
    "ai_assistant.list_audit_log": "action actor_username created_at id target_type",
    "ai_assistant.list_users": "email id is_active role username",
    "calendar._told": "agenda_id category description event_date id location start_time title",
    "citations.list_citations_tool": "amount_due_cents due_date payment_status reference_number",
    "codification.get_city_code_section_tool": "chapter section_number title",
    "codification.search_city_code_tool": "chapter section_number title",
    "communications.list_blog_posts_tool": "id is_published lead_in publish_at slug title",
    "communications.list_faqs_tool": "answer category id is_public question",
    "communications.list_form_submissions_tool": "created_at id status",
    "communications.list_forms_tool": "closes_at description fields form_kind id slug title",
    "communications.list_notices_tool": "category id is_published publish_at summary title",
    "communications.list_pages_tool": "id is_public slug summary title updated_at",
    "communications.search_directory_tool": "department email id is_elected name office_hours phone title_role",
    "communications.search_portal_info_tool": "answer body id lead_in question slug summary title",
    "complaints.get_complaint_details_tool": "assigned_to complaint_number content_type date_observed documents enforcement_stage final_resolution intake_channel investigation_report is_anonymous nov_compliance_deadline nov_required_action size_bytes status",
    "complaints.list_complaints_tool": "complaint_number date_observed enforcement_stage status",
    "complaints.list_work_orders_tool": "assigned_crew priority status work_order_number",
    "permits.list_compliance_programs_tool": "certificate_number cycle_months id inspector last_inspected_date last_result next_inspection_date program_type status unit_count",
    "permits.list_contractor_licenses_tool": "license_expires_at status",
    "permits.get_permit_details_tool": "submitted_at content_type estimated_value_cents fee_amount_cents id is_superseded payment_status permit_number permit_type_name permit_use_name review_notes revision_round size_bytes status",
    "permits.list_inspections_tool": "id inspector permit_number result scheduled_date",
    "permits.list_parcels_tool": "id zoning_district",
    "permits.list_permits_tool": "submitted_at fee_amount_cents permit_number permit_type_name permit_use_name status",
    "permits.name_permit_choice": "name",
    "permits.read_permit_document_tool": "permit_number",
    "records.list_foia_requests_tool": "assigned_to due_date request_number status",
    "records.search_records_tool": "category content_type doc_number files id is_public size_bytes tags",
    "reservations.list_facilities_tool": "capacity daily_fee deposit_amount description hour_rounding hourly_fee id name rules",
    "reservations.list_facility_reservations_tool": "contact_verified end_time event_date facility_name fee_text id payment_status reservation_number start_time status",
    "reservations.name_facility": "name",
    "spending._compare_checks_with_claims": "amount claimed claimed_on claims different missing month months number paid paid_on unpaid without_claim",
    "spending._get_spending_approval": "amount decided_on decisions invoiced_on invoices limit month_limit quarter_limit",
    "spending._search_claims": "alike amount check_number claimed_on number",
    "spending._told": "decided_on ends_on id left level limit month_limit percent quarter_limit spent status",
    "spots.list_spot_rentals_tool": "description ends_at id link_name name on_sale residents_only sales_close_at sales_open_at starts_at",
    "utilities._list_utility_bills": "account_number amount_due_cents due_date payment_status reference_number",
}


def _changing_functions() -> set[tuple[str, str]]:
    """The code behind tools that change data. A person reads their result, so it needs no marks."""
    found = set()
    for tool in all_tools():
        if tool.changes_data:
            run = tool.handler or tool.action
            run = inspect.getclosurevars(run).nonlocals.get("work", run)
            found.add((run.__module__, run.__name__))
    return found


def _unmarked(node: ast.AST) -> set[str]:
    """The columns read in this value, except inside wrap_untrusted(), a yes/no or a condition."""
    if isinstance(node, ast.Call) and ast.unparse(node.func) in ("wrap_untrusted", "bool"):
        return set()
    if isinstance(node, ast.IfExp):
        return _unmarked(node.body) | _unmarked(node.orelse)
    if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str):
        return {node.slice.value}
    return set().union(*(_unmarked(child) for child in ast.iter_child_nodes(node)))


def unmarked_fields(function: ast.AST) -> set[str]:
    values = [v for d in ast.walk(function) if isinstance(d, ast.Dict) for v in d.values]
    return set().union(*(_unmarked(v) for v in values))


def _reading_functions() -> dict[str, ast.FunctionDef]:
    changing = _changing_functions()
    paths = [*APP.glob("modules/*/*handlers.py"), *APP.glob("modules/*/*tools.py"), *APP.glob("ai_assistant/*_tools.py")]
    found = {}
    for path in paths:
        module = ".".join(path.relative_to(APP.parent).with_suffix("").parts)
        for function in ast.parse(path.read_text()).body:
            if isinstance(function, ast.FunctionDef) and (module, function.name) not in changing:
                found[f"{path.parent.name}.{function.name}"] = function
    return found


def test_reading_tools_mark_what_residents_write():
    found = {name: unmarked_fields(function) for name, function in _reading_functions().items()}
    new = {name: extra for name, fields in found.items() if (extra := fields - set(WRITTEN_BY_STAFF.get(name, "").split()))}
    assert not new, (
        f"The assistant is given these fields without marks: {new}. Put wrap_untrusted() around a field that a resident, "
        "an applicant or another website can write. If only staff or DocketHall write it, add it to WRITTEN_BY_STAFF."
    )
    unused = {name: gone for name, fields in WRITTEN_BY_STAFF.items() if (gone := set(fields.split()) - found.get(name, set()))}
    assert not unused, f"Take these out of WRITTEN_BY_STAFF: {unused}"


def test_a_field_without_marks_is_found():
    tool = "def t(rows): return {'a': [{'x': wrap_untrusted(r['name']), 'y': r['email'] or '', 'z': bool(r['phone'])} for r in rows]}"
    assert unmarked_fields(ast.parse(tool)) == {"email"}
