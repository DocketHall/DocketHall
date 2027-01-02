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


"""Who may use each assistant tool, and when it is switched off."""

import pytest
from app import ai_assistant
from app.ai_assistant import catalog

from tests.support.agendas import make_agenda
from tests.support.assistant import ADMIN, PUBLIC, done, refused, run, sql, staff

pytestmark = pytest.mark.usefixtures("api_app")

AGENDAS = ("agendas", ["agendas.manage"])
PERMITS = ("permits", ["permits.manage"])
RECORDS = ("records", ["records.manage"])
EVERYONE = []

# Each tool needs every (module, any of these permissions) pair in its row.
RULES = [
    ([AGENDAS],
     "create_agenda add_agenda_item update_agenda_item add_agenda_item_attachment generate_document_from_template create_todo finalize_agenda list_backlog_todos "
     "delete_agenda_item merge_agenda_items update_todo assign_todo_to_agenda decide_council_submission"),
    ([("agendas", ["agendas.manage", "agendas.submit"])],
     "list_council_submissions propose_agenda_item update_council_submission"),
    ([("agendas", ["agendas.manage", "agendas.submit", "agendas.view"])],
     "list_document_templates get_document_template"),
    ([("agendas", ["agendas.manage", "agendas.view"])], "list_agendas get_agenda_details search_decisions"),
    ([("agendas", EVERYONE)], "search_agendas"),
    ([AGENDAS, RECORDS], "archive_item_to_records"),
    ([PERMITS, AGENDAS], "push_permit_to_agenda"),
    ([PERMITS],
     "update_permit_status schedule_inspection list_permits get_permit_details read_permit_document list_inspections "
     "update_inspection add_permit_fee send_permit_message list_parcels create_parcel"),
    ([("permits", ["permits.manage", "permits.submit"])], "create_permit"),
    ([("permits", ["licensing.manage"]), PERMITS],
     "add_contractor_license list_contractor_licenses list_compliance_programs update_contractor_license "
     "create_compliance_program record_compliance_inspection"),
    ([("communications", ["notices.manage"])], "create_notice list_notices update_notice"),
    ([("communications", ["blog.manage"])], "create_blog_post list_blog_posts update_blog_post"),
    ([("communications", ["pages.manage"])], "create_page list_pages update_page"),
    ([("communications", ["directory.manage"])], "create_directory_entry create_faq update_directory_entry update_faq"),
    ([("communications", ["forms.manage"])], "list_form_submissions update_form"),
    ([("communications", ["settings.manage"])], "update_urgent_alert"),
    ([("communications", EVERYONE)], "search_portal_info search_directory list_forms list_faqs"),
    ([("complaints", ["complaints.manage"])], "update_complaint"),
    ([("complaints", ["complaints.work_orders"])], "create_work_order list_work_orders update_work_order"),
    ([("complaints", ["complaints.manage", "complaints.submit"])], "create_complaint"),
    ([("complaints", ["complaints.manage", "complaints.log"])], "list_complaints get_complaint_details"),
    ([RECORDS], "create_public_record list_foia_requests update_foia_request update_public_record"),
    ([("records", ["records.manage", "records.view"])], "search_records read_record_file"),
    ([("codification", ["codification.manage"])], "create_code_chapter create_code_section update_code_section"),
    ([("codification", EVERYONE)], "search_city_code get_city_code_section"),
    ([("calendar", ["calendar.manage"])],
     "create_calendar_event update_calendar_event delete_calendar_event"),
    ([("calendar", EVERYONE)], "list_calendar_events"),
    ([("reservations", ["calendar.manage"])],
     "list_facility_reservations create_facility create_facility_reservation decide_facility_reservation"),
    ([("reservations", EVERYONE)], "list_facilities"),
    ([("spots", EVERYONE)], "list_spot_rentals"),
    ([("spending", ["spending.manage", "spending.view"])],
     "list_spending_approvals get_spending_approval search_claims compare_checks_with_claims"),
    ([("utilities", ["utilities.manage"])], "create_utility_bill list_utility_bills"),
    ([("citations", ["citations.manage"])], "create_citation list_citations"),
    ([(None, ["billing.manage", "utilities.manage", "citations.manage", "licensing.manage"])], "record_bill_payment update_bill"),
    ([("ai_assistant", EVERYONE)], "search_external_website"),
    ([(None, EVERYONE)], "search_help list_action_items"),
]
ADMIN_ONLY = "toggle_module update_branding list_users update_user_role list_audit_log".split()
PUBLIC_TOOLS = {
    "search_city_code": "codification", "get_city_code_section": "codification", "search_portal_info": None,
    "search_directory": "directory", "list_faqs": "directory", "list_calendar_events": "calendar", "list_facilities": "reservations",
    "list_spot_rentals": "reservations",
    "list_forms": "forms", "list_agendas": "agendas", "search_agendas": "agendas", "get_agenda_details": "agendas",
    "list_notices": "notices", "list_blog_posts": "blog", "list_pages": "pages", "search_records": "records",
    "search_external_website": None, "search_help": None,
}
# Who sees each section on the staff screens while the city hides it.
STAFF_OF_SECTION = {
    "codification": ["codification.manage"], "directory": ["directory.manage"], "forms": ["forms.manage"],
    "notices": ["notices.manage"], "blog": ["blog.manage"], "pages": ["pages.manage"],
    "calendar": ["calendar.manage"], "reservations": ["calendar.manage"],
    "agendas": ["agendas.manage", "agendas.view"], "records": ["records.manage", "records.view"],
}
# The spots are shown among the reservations, and have staff of their own.
STAFF_OF_TOOL = {"list_spot_rentals": ["spots.manage"]}
CLOSED_IN_DEMO = (
    "search_external_website toggle_module update_branding update_urgent_alert delete_calendar_event update_user_role "
    "delete_agenda_item merge_agenda_items archive_item_to_records create_notice update_notice create_blog_post update_blog_post "
    "create_page update_page update_form create_directory_entry update_directory_entry create_faq update_faq "
    "create_calendar_event update_calendar_event create_facility decide_facility_reservation create_public_record "
    "update_public_record update_foia_request create_code_chapter create_code_section update_code_section "
    "add_agenda_item_attachment generate_document_from_template add_contractor_license update_contractor_license"
).split()

every_rule = pytest.mark.parametrize("needs,tools", [(n, t.split()) for n, t in RULES], ids=[t.split()[0] for _, t in RULES])


@pytest.fixture(autouse=True)
def _all_features_on(admin_client):
    for module, features in (("ai_assistant", ["permit_document_reading"]), ("permits", ["inspections", "field_inspector"])):
        body = {"enabled": True, "features": dict.fromkeys(features, True)}
        assert admin_client.patch(f"/api/modules/admin/{module}", json=body).status_code == 200


def test_every_tool_the_assistant_offers_has_a_rule_here():
    listed = [t for _, tools in RULES for t in tools.split()] + ADMIN_ONLY
    assert sorted(listed) == sorted(t.name for t in ai_assistant.all_tools())


@every_rule
def test_staff_need_each_permission_of_a_tool(needs, tools):
    accepted = [perms for _, perms in needs if perms]
    for tool in tools:
        for perms in accepted:
            others = [p for group in accepted if group is not perms for p in group] + ["settings.view", "gallery.manage"]
            assert "Insufficient permissions" in refused(tool, staff(*others)), tool
            for perm in perms:
                assert ai_assistant.check_tool_access(tool, staff(perm, *others)) is None, (tool, perm)
        if not accepted:
            assert ai_assistant.check_tool_access(tool, staff()) is None, tool


@every_rule
def test_a_tool_is_off_while_its_module_is_off(admin_client, needs, tools):
    for module in filter(None, (m for m, _ in needs)):
        sql("UPDATE core_modules SET enabled = FALSE WHERE module_id = %s", module)
        if not sql("SELECT 1 FROM core_modules WHERE module_id = %s", module):
            sql("INSERT INTO core_modules (module_id, enabled) VALUES (%s, FALSE)", module)
        for tool in tools:
            assert f"'{module}' module is currently disabled" in refused(tool), tool
        sql("UPDATE core_modules SET enabled = TRUE WHERE module_id = %s", module)


@pytest.mark.parametrize("tool", ADMIN_ONLY)
def test_only_an_administrator_manages_users_modules_and_branding(tool):
    everything = [p for needs, _ in RULES for _, perms in needs for p in perms] + ["settings.manage"]
    assert "Administrator access is required" in refused(tool, staff(*everything))
    assert ai_assistant.check_tool_access(tool, ADMIN) is None


def test_residents_get_only_the_public_read_tools():
    declared = {t.name for t in ai_assistant.all_tools()}
    for tool in declared - set(PUBLIC_TOOLS):
        assert "public portal" in refused(tool, PUBLIC), tool
    assert {t for t in declared if ai_assistant.check_tool_access(t, PUBLIC) is None} == set(PUBLIC_TOOLS)


@pytest.mark.parametrize("tool,card", [(t, c) for t, c in PUBLIC_TOOLS.items() if c])
def test_a_section_hidden_on_the_portal_is_only_for_its_staff(tool, card):
    sql("UPDATE site_settings SET home_hidden_cards = %s::jsonb WHERE id = 1", f'["{card}"]')
    its_staff = STAFF_OF_TOOL.get(tool, STAFF_OF_SECTION[card])
    others = staff(*{p for perms in STAFF_OF_SECTION.values() for p in perms} - set(its_staff))
    assert f"'{card}' section is currently hidden" in refused(tool, PUBLIC)
    assert ai_assistant.check_tool_access(tool, others) is not None
    for user in (ADMIN, *(staff(permission) for permission in its_staff)):
        assert ai_assistant.check_tool_access(tool, user) is None, user


def test_demo_sites_close_the_tools_that_change_published_content(monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "true")
    for tool in CLOSED_IN_DEMO:
        assert "Demo Mode" in refused(tool), tool
    refusing = {t.name for t in ai_assistant.all_tools() if "Demo Mode" in (ai_assistant.check_tool_access(t.name, ADMIN) or "")}
    assert refusing == set(CLOSED_IN_DEMO)


def test_tools_that_remove_or_reconfigure_also_check_demo_mode_themselves(admin_client, monkeypatch):
    agenda = make_agenda(admin_client, "Budget", "Parade")
    first, second = (item["id"] for item in agenda["items"])
    event = done("create_calendar_event", title="Fair", event_date="2027-07-04")["event_id"]
    sql("INSERT INTO users (username, email, password_hash, role) VALUES ('pat', 'pat@example.com', 'x', 'read_only')")
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setattr(catalog, "_closed_in_demo", lambda _tool: False)
    item = {"agenda_id": agenda["id"], "item_id": first}
    for tool, args in {
        "toggle_module": {"module_id": "gallery", "enabled": False},
        "update_branding": {"city_title": "Elsewhere"},
        "update_urgent_alert": {"enabled": True, "message": "Boil water"},
        "delete_calendar_event": {"event_id": event},
        "update_user_role": {"username": "pat", "is_active": False},
        "delete_agenda_item": item,
        "merge_agenda_items": {"agenda_id": agenda["id"], "keep_item_id": first, "remove_item_id": second, "title": "Both"},
        "archive_item_to_records": item,
        "add_agenda_item_attachment": {**item, "title": "Memo", "content": "Text"},
    }.items():
        assert "demo" in run(tool, **args)["error"].lower(), tool


@pytest.mark.parametrize("method,path,body", [
    ("post", "/api/modules/admin/preset", {"preset": "starter"}),
    ("patch", "/api/modules/admin/calendar", {"enabled": False}),
    ("put", "/api/payments/automation-settings", {"flat_fee": "$5.00"}),
    ("post", "/api/permits/renewals/generate", {}),
    ("post", "/api/codification/sections/1/extract-pdf", None),
    ("put", "/api/ai/config", {}),
    ("delete", "/api/ai/config", None),
    ("put", "/api/payments/admin/stripe", {}),
    ("delete", "/api/users/999999", None),
])
def test_demo_sites_refuse_the_matching_pages_too(admin_client, monkeypatch, method, path, body):
    from app.middleware import demo_mode

    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setattr(demo_mode, "_DEMO_BLOCKED_MUTATION_PREFIXES", ())  # each page has its own check behind this one
    res = admin_client.request(method, path, json=body)
    assert res.status_code == 403 and "demo" in res.text.lower(), res.text


@pytest.mark.parametrize("path", ["/api/ai/config", "/api/payments/admin/anything", "/api/modules/admin/calendar"])
def test_demo_sites_refuse_settings_changes_before_reaching_the_page(admin_client, monkeypatch, path):
    monkeypatch.setenv("DEMO_MODE", "true")
    res = admin_client.put(path, json={})
    assert (res.status_code, res.json()["detail"]) == (403, "This action is disabled in Demo Mode.")
