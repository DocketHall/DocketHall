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
"""A permit waits for the approvals of other agencies that staff marked as required."""

import pytest

from tests.support.days import day
from tests.support.payments import make_permit, ok, sql, uid
from tests.support.permits import attach, pdf_text, permit_with_status, set_status
from tests.support.questions import agree, question

URL = "/api/permits"


@pytest.fixture
def permit(admin_client, applicant_client):
    return make_permit(admin_client, applicant_client)


def add(admin, permit, agency="DNR", **values):
    saved = ok(admin.post(f"{URL}/{permit['id']}/agency-approvals", json={"agency": agency, **values}), 201)
    return next(a for a in saved["agency_approvals"] if a["agency"] == agency)


def change(admin, permit, approval, **values):
    return admin.patch(f"{URL}/{permit['id']}/agency-approvals/{approval['id']}", json=values)


def read(client, permit):
    return ok(client.get(f"{URL}/{permit['id']}"))


def held_for_issue(admin, permit):
    return question(admin.patch(f"{URL}/{permit['id']}", json={"status": "issued"}))["because"]


def refused(res, status=400):
    assert res.status_code == status, res.text
    [error] = res.json()["detail"]
    return error["loc"][-1], error["msg"]


def test_a_permit_is_issued_once_every_required_approval_is_in(admin_client, permit):
    set_status(permit, "approved")
    first, second = add(admin_client, permit, "DNR"), add(admin_client, permit, "Watershed District")
    add(admin_client, permit, "County", is_required=False)
    assert "Approvals of other agencies have not been received: DNR, Watershed District." in held_for_issue(admin_client, permit)
    ok(change(admin_client, permit, first, received_on=day(0)))
    assert "Approvals of other agencies have not been received: Watershed District." in held_for_issue(admin_client, permit)
    saved = ok(change(admin_client, permit, second, received_on=day(-3), approval_number=" W-12 ", expires_on=day(0)))
    assert (saved["outstanding_agencies"], saved["agency_approvals"][1]["approval_number"]) == ([], "W-12")
    assert ok(admin_client.patch(f"{URL}/{permit['id']}", json={"status": "issued"}))["status"] == "issued"


def test_staff_can_issue_without_it_by_giving_a_reason(admin_client, permit):
    add(admin_client, permit)
    set_status(permit, "approved")
    left = ok(admin_client.get(f"{URL}/{permit['id']}/next"))["left"]
    assert {"text": "Approvals of other agencies have not been received: DNR.", "tab": "approvals"} in left
    saved = ok(agree(admin_client, "PATCH", f"{URL}/{permit['id']}", json={"status": "issued"}, reason="DNR called"))
    assert saved["status"] == "issued"
    assert any("DNR called" in entry["note"] and "other agencies" in entry["note"] for entry in saved["activity_log"])


def test_approving_the_application_does_not_wait_for_another_agency(admin_client, permit):
    sql("DELETE FROM permit_workflow_steps WHERE permit_id = %s", permit["id"])
    add(admin_client, permit)
    assert ok(admin_client.patch(f"{URL}/{permit['id']}", json={"status": "approved"}))["status"] == "approved"


@pytest.mark.parametrize(("values", "state"), [
    ({}, "awaited"),
    ({"is_required": False}, "not_required"),
    ({"received_on": -9}, "received"),
    ({"received_on": -9, "expires_on": 0}, "received"),
    ({"received_on": -9, "expires_on": -1}, "expired"),
    ({"expires_on": -1}, "awaited"),
    ({"is_required": False, "received_on": 0}, "received"),
    ({"is_required": False, "received_on": -9, "expires_on": -1}, "expired"),
])
def test_an_approval_counts_through_the_day_it_expires(admin_client, permit, values, state):
    approval = add(admin_client, permit, **{name: day(value) if name.endswith("_on") else value for name, value in values.items()})
    assert approval["state"] == state
    missing = {"awaited": ["DNR"], "expired": ["DNR (expired)"]}.get(state, []) if approval["is_required"] else []
    assert read(admin_client, permit)["outstanding_agencies"] == missing


def test_days_that_cannot_be_are_refused(admin_client, permit):
    approval = add(admin_client, permit, received_on=day(-2), expires_on=day(5))
    assert refused(change(admin_client, permit, approval, received_on=day(1))) == ("received_on", "The day it was received cannot be in the future")
    assert refused(change(admin_client, permit, approval, expires_on=day(-3))) == ("expires_on", "The approval cannot expire before it was received")
    assert refused(change(admin_client, permit, approval, expires_on="soon"))[0] == "expires_on"
    later = admin_client.post(f"{URL}/{permit['id']}/agency-approvals", json={"agency": "County", "received_on": day(1)})
    assert refused(later)[0] == "received_on"
    assert read(admin_client, permit)["agency_approvals"] == [approval]


def test_a_date_can_be_taken_out_again(admin_client, permit):
    approval = add(admin_client, permit, received_on=day(-2), expires_on=day(5), approval_number="7")
    saved = ok(change(admin_client, permit, approval, received_on="", expires_on="", approval_number=""))["agency_approvals"]
    assert saved == [{**approval, "received_on": "", "expires_on": "", "approval_number": "", "state": "awaited"}]


def test_an_agency_is_on_a_permit_once(admin_client, applicant_client, permit):
    add(admin_client, permit)
    again = admin_client.post(f"{URL}/{permit['id']}/agency-approvals", json={"agency": " dnr "})
    assert refused(again, 409) == ("agency", "This agency is already on the permit")
    other = add(admin_client, permit, "County")
    assert refused(change(admin_client, permit, other, agency="Dnr"), 409)[0] == "agency"
    assert add(admin_client, make_permit(admin_client, applicant_client))["agency"] == "DNR"


def test_a_change_is_only_to_the_approval_of_that_permit(admin_client, applicant_client, permit):
    other = make_permit(admin_client, applicant_client)
    mine, theirs, more = add(admin_client, permit), add(admin_client, other), add(admin_client, permit, "County")
    assert change(admin_client, permit, theirs, received_on=day(0)).status_code == 404
    url = f"{URL}/{permit['id']}/agency-approvals"
    assert agree(admin_client, "DELETE", f"{url}/{theirs['id']}").status_code == 404
    ok(change(admin_client, permit, mine, approval_number="A-1"))
    assert read(admin_client, other)["agency_approvals"] == [theirs]
    assert question(admin_client.delete(f"{url}/{mine['id']}"))["because"][0] == "The permit no longer waits for it."
    assert ok(agree(admin_client, "DELETE", f"{url}/{mine['id']}"))["agency_approvals"] == [more]
    assert read(admin_client, other)["agency_approvals"] == [theirs]


def test_every_change_is_in_both_logs(admin_client, permit):
    approval = add(admin_client, permit)
    ok(change(admin_client, permit, approval, received_on=day(-1), expires_on=day(9), approval_number="A-1"))
    ok(agree(admin_client, "DELETE", f"{URL}/{permit['id']}/agency-approvals/{approval['id']}"))
    words = f"DNR, required, received {day(-1)}, number A-1, expires {day(9)}"
    log = [(entry["action"], entry["note"]) for entry in read(admin_client, permit)["activity_log"] if "Agency" in entry["action"]]
    assert log == [("Agency Approval Added", "DNR"), ("Agency Approval Updated", words), ("Agency Approval Removed", f"Removed the approval of {words}")]
    audited = sql("SELECT array_agg(action ORDER BY id) FROM core_audit_log WHERE action LIKE 'permits.agency%%'")[0]
    assert audited == ["permits.agency_added", "permits.agency_updated", "permits.agency_deleted"]


def test_an_applicant_reads_what_is_awaited_and_changes_nothing(admin_client, applicant_client, permit):
    approval = add(admin_client, permit)
    mine = read(applicant_client, permit)
    assert (mine["agency_approvals"], mine["outstanding_agencies"]) == ([approval], ["DNR"])
    url = f"{URL}/{permit['id']}/agency-approvals"
    assert applicant_client.post(url, json={"agency": "County"}).status_code == 403
    assert applicant_client.patch(f"{url}/{approval['id']}", json={"is_required": False}).status_code == 403
    assert applicant_client.delete(f"{url}/{approval['id']}").status_code == 403


def test_an_applicant_is_told_which_approvals_to_get(admin_client, applicant_client):
    permit = permit_with_status(admin_client, applicant_client, "submitted")
    sql("UPDATE permit_uses SET requires_plans = TRUE WHERE id = %s", permit["permit_use_id"])
    approval = add(admin_client, permit)
    get = "Get the approval of these agencies and send it to the city: DNR."
    assert read(applicant_client, permit)["what_next"] == f"Add these on the Documents tab: Design Plans. The city needs them to decide. {get}"
    ok(attach(applicant_client, permit), 201)
    assert read(applicant_client, permit)["what_next"] == f"{get} The permit cannot be issued before that."
    set_status(permit, "approved")
    assert read(applicant_client, permit)["what_next"] == f"{get} Pay the $100.00 that is due. The city then issues your permit."
    sql("UPDATE permits SET payment_status = 'waived' WHERE id = %s", permit["id"])
    assert read(applicant_client, permit)["what_next"] == f"{get} The city then issues your permit."
    ok(change(admin_client, permit, approval, received_on=day(0)))
    assert read(applicant_client, permit)["what_next"] == "The permit is not issued yet. We will email you when it is."


def test_a_permit_paid_online_waits_for_the_agencies_too(admin_client, permit):
    """Automatic issue after a payment goes by the same list."""
    from app.db import pool
    from app.modules.permits.loading import get_permit_or_404
    from app.modules.permits.status.holds import holding_back

    add(admin_client, permit)
    with pool.connection() as conn:
        assert "Approvals of other agencies have not been received: DNR." in holding_back(conn, get_permit_or_404(conn, permit["id"]), "issued")


def settings(admin, **values):
    return admin.put(f"{URL}/admin/settings", json=values)


def test_a_city_sets_the_agencies_to_choose_from(admin_client):
    assert ok(admin_client.get(f"{URL}/public/catalog"))["settings"]["outside_agencies"] == []
    saved = ok(settings(admin_client, outside_agencies=[" DNR ", "", "County", "dnr"]))
    assert saved["outside_agencies"] == ["DNR", "County"]
    assert ok(settings(admin_client, general_instructions="Hello"))["outside_agencies"] == ["DNR", "County"]
    assert ok(settings(admin_client, outside_agencies=[]))["outside_agencies"] == []
    assert ok(settings(admin_client, outside_agencies=["x" * 200]))["outside_agencies"] == ["x" * 200]
    assert settings(admin_client, outside_agencies=["x" * 201]).status_code == 422


def test_a_name_is_needed(admin_client, permit):
    assert admin_client.post(f"{URL}/{permit['id']}/agency-approvals", json={"agency": "  "}).status_code == 422
    assert admin_client.post(f"{URL}/999999/agency-approvals", json={"agency": uid()}).status_code == 404


def test_the_permit_pdf_lists_the_approvals(admin_client, applicant_client, permit):
    def printed():
        return pdf_text(applicant_client.get(f"{URL}/{permit['id']}/pdf").content)

    assert "ApprovalsofOtherAgencies" not in printed()
    add(admin_client, permit, "Lakes <and> Rivers")
    add(admin_client, permit, "County", is_required=False)
    add(admin_client, permit, "Watershed District", received_on="2026-01-05", approval_number="W<7>", expires_on="2099-01-06")
    add(admin_client, permit, "State", received_on="2026-01-07", expires_on="2026-01-08")
    text = printed()
    for line in (
        "Approvals of Other Agencies", "Lakes <and> Rivers (Not Received)", "County (Not Required)",
        "Watershed District (Received 5 Jan 2026, permit number W<7>, expires 6 Jan 2099)", "State (Received 7 Jan 2026, expired 8 Jan 2026)",
    ):
        assert line.replace(" ", "") in text, text


def test_a_demonstration_site_keeps_its_approvals(admin_client, permit, monkeypatch):
    from app.auth import config

    approval = add(admin_client, permit)
    monkeypatch.setattr(config, "is_demo_mode", lambda: True)
    assert agree(admin_client, "DELETE", f"{URL}/{permit['id']}/agency-approvals/{approval['id']}").status_code == 403
