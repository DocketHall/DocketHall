"""A contractor whose insurance has expired cannot be named on a resident's application."""

import pytest

from tests.support.clock import set_clock
from tests.support.payments import ok, sql
from tests.support.permits import make_contractor
from tests.features.permits.test_applying import URL, application, choice

TODAY = "2026-07-10"


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    set_clock(monkeypatch, f"{TODAY}T18:00:00+00:00")


def refused(res):
    assert res.status_code == 400, res.text
    assert res.json()["detail"][0]["loc"] == ["body", "contractor_id"]
    assert "insurance of Oakridge Builders has expired" in res.json()["detail"][0]["msg"]


def lapsed(admin, **over):
    return make_contractor(admin, insurance_expires_at="2020-01-01", **over)


@pytest.mark.parametrize(("expires", "expired"), [("2020-01-01", True), ("2026-07-09", True), (TODAY, False), ("", False)])
def test_the_picker_says_whose_insurance_has_expired(admin_client, applicant_client, expires, expired):
    contractor = make_contractor(admin_client, insurance_expires_at=expires)
    (listed,) = ok(applicant_client.get("/api/permits/contractors/registered"))
    assert (listed["id"], listed["insurance_expired"]) == (contractor["id"], expired)
    res = applicant_client.post(URL, json=application(choice(admin_client), contractor_id=contractor["id"]))
    if expired:
        refused(res)
        assert sql("SELECT count(*) FROM permits") == (0,)
    else:
        ok(res, 201)


def test_a_license_number_does_not_get_around_the_refusal(admin_client, applicant_client):
    contractor = lapsed(admin_client)
    res = applicant_client.post(URL, json=application(choice(admin_client), contractor_license=contractor["license_number"]))
    refused(res)


def test_a_draft_may_name_them_but_cannot_be_sent(admin_client, applicant_client):
    contractor = lapsed(admin_client)
    body = application(choice(admin_client), contractor_id=contractor["id"], save_as_draft=True)
    draft = ok(applicant_client.post(URL, json=body), 201)
    refused(applicant_client.post(f"{URL}/{draft['id']}/submit"))
    assert sql("SELECT status FROM permits WHERE id = %s", draft["id"]) == ("draft",)
    ok(admin_client.post(f"{URL}/{draft['id']}/submit"))


def test_staff_may_still_record_them(admin_client):
    contractor = lapsed(admin_client)
    ok(admin_client.post(URL, json=application(choice(admin_client), contractor_id=contractor["id"])), 201)


def test_a_correction_cannot_name_them_but_keeps_one_already_named(admin_client, applicant_client):
    named = make_contractor(admin_client)
    other = lapsed(admin_client)
    permit = ok(applicant_client.post(URL, json=application(choice(admin_client), contractor_id=named["id"])), 201)
    ok(admin_client.patch(f"{URL}/{permit['id']}", json={"status": "needs_info", "review_notes": "Add the owner."}))
    refused(applicant_client.patch(f"{URL}/{permit['id']}/draft", json={"contractor_id": other["id"]}))
    assert sql("SELECT contractor_id FROM permits WHERE id = %s", permit["id"]) == (named["id"],)
    sql("UPDATE contractor_licenses SET insurance_expires_at = '2020-01-01' WHERE id = %s", named["id"])
    ok(applicant_client.patch(f"{URL}/{permit['id']}/draft", json={"project_name": "Deck"}))


def test_the_expired_insurance_of_another_contractor_stops_nobody(admin_client, applicant_client):
    lapsed(admin_client)
    insured = make_contractor(admin_client)
    ok(applicant_client.post(URL, json=application(choice(admin_client), contractor_id=insured["id"])), 201)
