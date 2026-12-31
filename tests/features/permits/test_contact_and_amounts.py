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



"""The phone numbers, amounts and ways to reply that permit and licensing forms accept, and what stored text they leave alone."""

import pytest

from tests.support.payments import make_permit, ok, sql, uid
from tests.support.permits import make_contractor, set_status
from tests.support.questions import agree


def blamed(res):
    """The fields a refusal names."""
    assert res.status_code in (400, 422), res.text
    return [part["loc"][-1] for part in res.json()["detail"]]


def stored(permit, column):
    return sql(f"SELECT {column} FROM permits WHERE id = %s", permit["id"])[0]


def new_application(admin):
    permit = make_permit(admin, admin)
    return {
        "permit_type_id": permit["permit_type_id"], "permit_use_id": permit["permit_use_id"], "applicant_name": "Alex Applicant", "property_address": "1 Main St", "accepted_terms": True}


BAD = [("applicant_phone", "call me"), ("estimated_value", "15k"), ("estimated_value", "about $15,000"), ("estimated_value", "$10,000 - $15,000")]


@pytest.mark.parametrize(("field", "text"), BAD)
def test_a_new_application_refuses_what_cannot_be_dialed_or_counted(admin_client, applicant_client, field, text):
    body = new_application(admin_client)
    for draft in (False, True):
        assert blamed(applicant_client.post("/api/permits", json={**body, field: text, "save_as_draft": draft})) == [field]


@pytest.mark.parametrize(("typed", "shown"), [
    ("", ""), ("0", "$0.00"), ("15000", "$15,000.00"), ("$15,000", "$15,000.00"), ("7875.00", "$7,875.00"), (" $1,234.50 ", "$1,234.50"),
])
def test_one_amount_is_read_however_it_was_typed(admin_client, applicant_client, typed, shown):
    assert make_permit(admin_client, applicant_client, estimated_value=typed)["estimated_value"] == shown


def test_a_phone_stored_earlier_stays_until_it_is_changed(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client)
    text = "call me"
    sql("UPDATE permits SET applicant_phone = %s WHERE id = %s", text, permit["id"])
    for status, client, url in (("draft", applicant_client, f"/api/permits/{permit['id']}/draft"),
                                ("under_review", admin_client, f"/api/permits/{permit['id']}")):
        set_status(permit, status)
        assert ok(client.patch(url, json={"applicant_phone": text, "project_name": "Yard"}))["applicant_phone"] == text
        assert blamed(client.patch(url, json={"applicant_phone": text + "!", "project_name": "Lost"})) == ["applicant_phone"]
        assert (stored(permit, "applicant_phone"), stored(permit, "project_name")) == (text, "Yard")
    assert ok(admin_client.patch(f"/api/permits/{permit['id']}", json={"applicant_phone": "555-0100"}))["applicant_phone"] == "555-0100"


def test_a_changed_value_must_be_one_amount_and_can_be_cleared(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client, estimated_value="$700")
    for status, client, url in (("draft", applicant_client, f"/api/permits/{permit['id']}/draft"),
                                ("under_review", admin_client, f"/api/permits/{permit['id']}")):
        set_status(permit, status)
        assert blamed(client.patch(url, json={"estimated_value": "about $900", "project_name": "Lost"})) == ["estimated_value"]
        assert ok(client.patch(url, json={"estimated_value": "$900"}))["estimated_value"] == "$900.00"
        assert ok(client.patch(url, json={"project_name": "Yard"}))["estimated_value"] == "$900.00"
        assert ok(client.patch(url, json={"estimated_value": ""}))["estimated_value"] == ""


def test_a_new_quoted_fee_must_say_what_is_charged(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client)
    url = f"/api/permits/{permit['id']}"
    for fee in ("To be decided", "$120 + $3,500 refundable escrow", "$150 + $100/hr after 1 hr"):
        assert blamed(admin_client.patch(url, json={"fee_amount": fee})) == ["fee_amount"]
    for fee, saved in (("$1,120", "$1,120.00"), ("Free", "$0.00"), ("", "")):
        assert ok(admin_client.patch(url, json={"fee_amount": fee}))["fee_amount"] == saved
        assert ok(admin_client.patch(url, json={"review_notes": f"Seen {fee}"}))["fee_amount"] == saved


def test_contractors_and_property_agents_need_a_phone_that_can_be_dialed(admin_client, applicant_client):
    contractor = make_contractor(admin_client, phone="555-0100")
    body = {"license_number": f"LIC-{uid()}", "business_name": "Elm Builders", "phone": "none"}
    assert blamed(admin_client.post("/api/permits/contractors", json=body)) == ["phone"]
    assert blamed(admin_client.patch(f"/api/permits/contractors/{contractor['id']}", json={"phone": "none"})) == ["phone"]
    assert blamed(applicant_client.post("/api/permits/contractors/mine", json=body)) == ["phone"]
    assert blamed(agree(applicant_client, "PATCH", "/api/permits/contractors/mine", json={"phone": "none"})) == ["phone"]
    program = {"property_address": "1 Main St", "local_agent_phone": "ask at desk"}
    assert blamed(admin_client.post("/api/permits/compliance-programs", json=program)) == ["local_agent_phone"]


def test_an_application_needs_a_way_to_reply(admin_client, applicant_client):
    body = new_application(admin_client)
    ok(applicant_client.post("/api/permits", json=body), 201)  # the account has an email

    username = applicant_client.get("/api/me").json()["username"]
    sql("UPDATE users SET email = '' WHERE username = %s", username)
    assert blamed(applicant_client.post("/api/permits", json=body)) == ["applicant_email", "applicant_phone"]
    ok(applicant_client.post("/api/permits", json={**body, "applicant_phone": "555-0100"}), 201)
    ok(applicant_client.post("/api/permits", json={**body, "applicant_email": "alex@example.com"}), 201)

    draft = ok(applicant_client.post("/api/permits", json={**body, "save_as_draft": True}), 201)
    assert blamed(applicant_client.post(f"/api/permits/{draft['id']}/submit")) == ["applicant_email", "applicant_phone"]
    set_status(draft, "needs_info")
    assert blamed(applicant_client.post(f"/api/permits/{draft['id']}/resubmit")) == ["applicant_email", "applicant_phone"]
    ok(applicant_client.patch(f"/api/permits/{draft['id']}/draft", json={"applicant_phone": "555-0100"}))
    ok(applicant_client.post(f"/api/permits/{draft['id']}/resubmit"))


def test_the_assistant_repeats_a_refusal_in_words(admin_client):
    from app.modules.permits.handlers import create_permit_tool
    from app.registry.tool_helpers import rest_action

    use = make_permit(admin_client, admin_client)
    args = {"permit_type_name": use["permit_type_name"], "permit_use_name": use["permit_use_name"], "accepted_terms": True}
    me = admin_client.get("/api/me").json()
    assert rest_action("create_permit", create_permit_tool)(args, me)[0] == {"ok": False, "error": "applicant_name: This is required"}
