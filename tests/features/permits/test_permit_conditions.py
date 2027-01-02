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

"""What staff and applicants are told comes next: everything in the way at once, and where it is settled."""
"""Conditions of a permit, and documents to record with the county, hold the step that staff chose for them."""

import pytest

from tests.support.days import day
from tests.support.payments import make_permit, ok, sql
from tests.support.permits import pdf_text, set_status
from tests.support.questions import agree, question

URL = "/api/permits"


@pytest.fixture
def permit(admin_client, applicant_client):
    made = make_permit(admin_client, applicant_client)
    sql("DELETE FROM permit_workflow_steps WHERE permit_id = %s", made["id"])
    sql("UPDATE permits SET payment_status = 'waived' WHERE id = %s", made["id"])
    return made


def add(admin, permit, description="Plant a hedge", **values):
    return ok(admin.post(f"{URL}/{permit['id']}/conditions", json={"description": description, **values}), 201)["conditions"][-1]


def change(admin, permit, condition, **values):
    return admin.patch(f"{URL}/{permit['id']}/conditions/{condition['id']}", json=values)


def read(client, permit):
    return ok(client.get(f"{URL}/{permit['id']}"))


def move(admin, permit, status):
    return admin.patch(f"{URL}/{permit['id']}", json={"status": status})


def refused(res):
    assert res.status_code == 400, res.text
    [error] = res.json()["detail"]
    return error["loc"][-1], error["msg"]


def test_a_condition_holds_the_step_it_is_needed_for(admin_client, permit):
    set_status(permit, "approved")
    first, last = add(admin_client, permit, "Plant a hedge."), add(admin_client, permit, "Seed the lawn", hold_step="closed")
    add(admin_client, permit, "Work from 7 to 7", hold_step="none")
    assert question(move(admin_client, permit, "issued"))["because"] == ["Conditions are not met: Plant a hedge."]
    ok(change(admin_client, permit, first, met_on=day(0)))
    assert ok(move(admin_client, permit, "issued"))["status"] == "issued"
    assert "Conditions are not met: Seed the lawn." in question(move(admin_client, permit, "closed"))["because"]
    ok(change(admin_client, permit, last, met_on=day(-1)))
    asked = move(admin_client, permit, "closed")
    assert "Conditions" not in asked.text


def test_a_condition_passed_over_at_issue_holds_the_closing(admin_client, permit):
    add(admin_client, permit)
    set_status(permit, "approved")
    left = ok(admin_client.get(f"{URL}/{permit['id']}/next"))["left"]
    assert left == [{"text": "Conditions are not met: Plant a hedge.", "tab": "approvals"}]
    ok(agree(admin_client, "PATCH", f"{URL}/{permit['id']}", json={"status": "issued"}, reason="In spring"))
    assert "Conditions are not met: Plant a hedge." in question(move(admin_client, permit, "closed"))["because"]


def test_approval_waits_for_no_condition(admin_client, permit):
    add(admin_client, permit)
    assert ok(move(admin_client, permit, "approved"))["status"] == "approved"


def test_a_document_is_recorded_with_its_day_and_its_number(admin_client, permit):
    set_status(permit, "approved")
    deed = add(admin_client, permit, "Deed restriction", kind="recording")
    assert question(move(admin_client, permit, "issued"))["because"] == ["Conditions are not met: Deed restriction (to be recorded with the county)."]
    both = "Enter both the day it was recorded and its document number"
    assert refused(change(admin_client, permit, deed, met_on=day(0))) == ("document_number", both)
    assert refused(change(admin_client, permit, deed, document_number="A-9")) == ("met_on", both)
    again = admin_client.post(f"{URL}/{permit['id']}/conditions", json={"description": "Plat", "kind": "recording", "document_number": "A-9"})
    assert refused(again) == ("met_on", both)
    saved = ok(change(admin_client, permit, deed, met_on=day(-1), document_number=" A-9 "))["conditions"]
    assert saved == [{**deed, "met_on": day(-1), "document_number": "A-9", "state": "met"}]
    assert refused(change(admin_client, permit, deed, document_number=" ")) == ("document_number", both)
    assert ok(change(admin_client, permit, deed, met_on="", document_number=""))["conditions"] == [deed]
    ok(change(admin_client, permit, deed, met_on=day(-1), document_number="A-9"))
    assert ok(move(admin_client, permit, "issued"))["status"] == "issued"


def test_a_condition_needs_no_document_number(admin_client, permit):
    assert add(admin_client, permit, met_on=day(0))["state"] == "met"


@pytest.mark.parametrize(("values", "state"), [
    ({}, "open"), ({"hold_step": "closed"}, "open"), ({"hold_step": "none"}, "continuing"), ({"hold_step": "none", "met_on": 0}, "met"),
])
def test_where_a_condition_stands(admin_client, permit, values, state):
    assert add(admin_client, permit, **{k: day(v) if k == "met_on" else v for k, v in values.items()})["state"] == state


def test_a_day_to_come_is_refused(admin_client, permit):
    condition = add(admin_client, permit)
    assert refused(change(admin_client, permit, condition, met_on=day(1))) == ("met_on", "The day cannot be in the future")
    assert refused(change(admin_client, permit, condition, met_on="soon"))[0] == "met_on"
    assert admin_client.post(f"{URL}/{permit['id']}/conditions", json={"description": " "}).status_code == 422
    assert admin_client.post(f"{URL}/999999/conditions", json={"description": "Hedge"}).status_code == 404


def test_a_long_condition_is_cut_in_the_list_of_what_is_left(admin_client, permit):
    add(admin_client, permit, "Plant " + "a hedge " * 60)
    set_status(permit, "approved")
    [text] = question(move(admin_client, permit, "issued"))["because"]
    assert text.endswith("a hedge….") and 120 < len(text) < 150


def test_a_change_is_only_to_the_condition_of_that_permit(admin_client, applicant_client, permit):
    other = make_permit(admin_client, applicant_client)
    mine, theirs, more = add(admin_client, permit), add(admin_client, other), add(admin_client, permit, "Fence")
    url = f"{URL}/{permit['id']}/conditions"
    assert change(admin_client, permit, theirs, met_on=day(0)).status_code == 404
    assert agree(admin_client, "DELETE", f"{url}/{theirs['id']}").status_code == 404
    ok(change(admin_client, permit, mine, description="Plant two hedges"))
    assert read(admin_client, other)["conditions"] == [theirs]
    assert question(admin_client.delete(f"{url}/{mine['id']}"))["because"][0].startswith("Condition of Approval: Plant two hedges")
    assert ok(agree(admin_client, "DELETE", f"{url}/{mine['id']}"))["conditions"] == [more]
    assert read(admin_client, other)["conditions"] == [theirs]


def test_every_change_is_in_both_logs(admin_client, permit):
    deed = add(admin_client, permit, "Deed", kind="recording", hold_step="closed")
    ok(change(admin_client, permit, deed, met_on=day(-1), document_number="7"))
    ok(agree(admin_client, "DELETE", f"{URL}/{permit['id']}/conditions/{deed['id']}"))
    add(admin_client, permit, "Hedge", met_on=day(0))
    log = [(entry["action"], entry["note"]) for entry in read(admin_client, permit)["activity_log"] if entry["action"].startswith("Condition")]
    start, recorded = "Document to Record with the County: Deed (before the permit is closed, ", f"recorded {day(-1)}, document 7)"
    assert log == [
        ("Condition Added", f"{start}not recorded)"), ("Condition Updated", start + recorded), ("Condition Removed", start + recorded),
        ("Condition Added", f"Condition of Approval: Hedge (before the permit is issued, met {day(0)})"),
    ]
    audited = sql("SELECT array_agg(action ORDER BY id) FROM core_audit_log WHERE action LIKE 'permits.condition%%'")[0]
    assert audited == ["permits.condition_added", "permits.condition_updated", "permits.condition_deleted", "permits.condition_added"]


def test_an_applicant_is_told_what_is_still_to_be_met_and_changes_nothing(admin_client, applicant_client, permit):
    first = add(admin_client, permit)
    add(admin_client, permit, "Seed the lawn", hold_step="closed")

    def told():
        return read(applicant_client, permit)["what_next"]

    assert told() == "Meet these conditions: Plant a hedge. The permit cannot be issued before that."
    set_status(permit, "approved")
    assert told() == "Meet these conditions: Plant a hedge. The city then issues your permit."
    set_status(permit, "issued")
    assert told().endswith(" Before the city closes the permit, meet these conditions: Plant a hedge; Seed the lawn.")
    sql("UPDATE permits SET permit_kind = 'annual_license' WHERE id = %s", permit["id"])
    assert "conditions" not in told()
    assert read(applicant_client, permit)["conditions"][0] == first
    url = f"{URL}/{permit['id']}/conditions"
    assert applicant_client.post(url, json={"description": "None"}).status_code == 403
    assert applicant_client.patch(f"{url}/{first['id']}", json={"met_on": day(0)}).status_code == 403
    assert applicant_client.delete(f"{url}/{first['id']}").status_code == 403


def test_the_certificate_names_a_condition_that_is_not_met(admin_client, permit):
    from app.modules.permits.status.holds import unfinished_business

    add(admin_client, permit, "Seed the lawn", hold_step="closed")
    assert unfinished_business(read(admin_client, permit)) == ["Conditions are not met: Seed the lawn."]


def test_the_permit_prints_its_conditions(admin_client, applicant_client, permit):
    def printed():
        return pdf_text(applicant_client.get(f"{URL}/{permit['id']}/pdf").content)

    assert "Conditions" not in printed()
    add(admin_client, permit, "Plant <two> hedges")
    add(admin_client, permit, "Work by day", hold_step="none")
    add(admin_client, permit, "Deed", kind="recording", met_on="2026-01-05", document_number="A-9")
    add(admin_client, permit, "Fence", met_on="2026-01-06")
    text = printed()
    for line in ("Plant <two> hedges (Not Met)", "Work by day (Continuing)", "Document to Record with the County: Deed (Recorded January 5, 2026, document A-9)", "Fence (Met January 6, 2026)"):
        assert line.replace(" ", "") in text, text


def test_a_demonstration_site_keeps_its_conditions(admin_client, permit, monkeypatch):
    from app.auth import config

    condition = add(admin_client, permit)
    monkeypatch.setattr(config, "is_demo_mode", lambda: True)
    assert agree(admin_client, "DELETE", f"{URL}/{permit['id']}/conditions/{condition['id']}").status_code == 403
