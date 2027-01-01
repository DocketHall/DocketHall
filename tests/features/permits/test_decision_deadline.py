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

"""How long the city has to decide: a permit type's days, a permit's own, extensions, and what staff may type."""

import csv
import io
import json

import pytest

from tests.support.clock import set_clock
from tests.support.payments import make_permit, ok, sql, uid
from tests.support.permits import set_status
from tests.support.questions import agree, question
from tests.support.two_editors import opened

NOON = "2026-03-11T18:00:00+00:00"  # Wednesday, March 11, in the city
TYPES = "/api/permits/admin/types"


@pytest.fixture(autouse=True)
def today(monkeypatch):
    set_clock(monkeypatch, NOON)


def a_type(admin, days=60, extended=120):
    return ok(admin.post(TYPES, json={"name": f"Variance {uid()}", "decision_days": days, "decision_days_extended": extended}), 201)


def a_permit(admin, applicant, kind=None, submitted="2026-03-01", status="under_review"):
    """An application of this type, sent in on this day."""
    permit = make_permit(admin, applicant)
    kind = kind or a_type(admin)
    sql("UPDATE permits SET permit_type_id = %s, created_at = %s WHERE id = %s RETURNING id", kind["id"], f"{submitted}T18:00:00+00:00", permit["id"])
    sql("UPDATE permit_activity_log SET created_at = %s WHERE permit_id = %s RETURNING id", f"{submitted}T18:00:00+00:00", permit["id"])
    set_status(permit, status)
    return permit


def url(permit):
    return f"/api/permits/{permit['id']}"


def save(admin, permit, **planning):
    return admin.patch(url(permit), json={"planning_data": planning})


def clock(admin, permit):
    return ok(admin.get(url(permit)))["statutory_clock"]


def blamed(res, field, words):
    """The server refused, at this field."""
    assert res.status_code in (400, 422), res.text
    detail = res.json()["detail"]
    assert isinstance(detail, list) and detail[0]["loc"][-1] == field and words in detail[0]["msg"], res.text


@pytest.fixture
def permit(admin_client, applicant_client):
    return a_permit(admin_client, applicant_client)


# ------------------------------------------------------------------ the days


def test_the_days_count_from_when_it_was_sent_in_until_staff_find_it_complete(admin_client, permit):
    first = clock(admin_client, permit)
    assert (first["counted_from"], first["start_date"], first["deadline_date"], first["statutory_days"]) == ("submitted", "2026-03-01", "2026-04-30", 60)
    ok(save(admin_client, permit, complete_date="2026-03-05"))
    then = clock(admin_client, permit)
    assert (then["counted_from"], then["deadline_date"], then["days_remaining"], then["urgency"]) == ("complete", "2026-05-04", 54, "ok")


def test_a_type_without_days_has_no_deadline(admin_client, applicant_client):
    permit = a_permit(admin_client, applicant_client, a_type(admin_client, None, None))
    ok(save(admin_client, permit, complete_date="2026-03-05"))
    found = clock(admin_client, permit)
    assert (found["applies"], found["started"], found["deadline_date"], found["urgency"]) == (False, False, "", "not_started")


def test_a_draft_has_days_but_no_deadline_yet(admin_client, applicant_client):
    permit = a_permit(admin_client, applicant_client, status="draft")
    found = ok(applicant_client.get(url(permit)))["statutory_clock"]
    assert (found["applies"], found["started"], found["days_allowed"]) == (True, False, 60)


@pytest.mark.parametrize(("own", "deadline"), [
    ({"decision_days": 90}, "2026-05-30"), ({"decision_days": "90"}, "2026-05-30"), ({"decision_days": ""}, "2026-04-30"),
    ({"decision_days": None}, "2026-04-30"), ({"decision_days": 0}, ""), ({"decision_days": 730}, "2028-02-29"), ({"decision_days": 1}, "2026-03-02"),
])
def test_a_permit_can_have_its_own_number_of_days(admin_client, permit, own, deadline):
    ok(save(admin_client, permit, **own))
    assert clock(admin_client, permit)["deadline_date"] == deadline


def test_blank_again_means_the_days_of_the_type(admin_client, permit):
    ok(save(admin_client, permit, decision_days=90, decision_days_extended=100))
    ok(save(admin_client, permit, decision_days="", decision_days_extended=""))
    found = clock(admin_client, permit)
    assert (found["days_allowed"], found["days_if_extended"]) == (60, 120)


@pytest.mark.parametrize("field", ["decision_days", "decision_days_extended"])
@pytest.mark.parametrize("typed", ["sixty", "60.5", 60.5, "-1", -1, 731, "99999999999999999999", True, "٦٠", "1e2", [60]])
def test_only_a_whole_number_of_days_is_taken(admin_client, permit, field, typed):
    blamed(save(admin_client, permit, **{field: typed}), field, "whole number of days")


def test_an_extension_of_no_days_is_refused(admin_client, permit):
    blamed(save(admin_client, permit, decision_days_extended=0), "decision_days_extended", "from 1 to 730")


@pytest.mark.parametrize("extended", [59, 60])
def test_the_extended_days_are_the_total(admin_client, permit, extended):
    blamed(save(admin_client, permit, decision_days_extended=extended), "decision_days_extended", "more than 60 days")
    ok(save(admin_client, permit, decision_days_extended=61))


def test_a_permit_without_a_deadline_cannot_be_extended(admin_client, permit):
    blamed(save(admin_client, permit, decision_days=0, decision_days_extended=120), "decision_days_extended", "Enter the days to decide first")


def test_its_own_days_past_the_extension_of_the_type_leave_no_extension(admin_client, permit):
    ok(save(admin_client, permit, decision_days=150))
    found = clock(admin_client, permit)
    assert (found["days_allowed"], found["days_if_extended"]) == (150, None)


# ------------------------------------------------------------------ the permit type


def test_a_type_keeps_its_days_and_can_lose_them(admin_client):
    kind = a_type(admin_client)
    assert (kind["decision_days"], kind["decision_days_extended"]) == (60, 120)
    changed = ok(admin_client.patch(f"{TYPES}/{kind['id']}", json={"description": "Another"}))
    assert (changed["decision_days"], changed["decision_days_extended"]) == (60, 120)
    changed = ok(admin_client.patch(f"{TYPES}/{kind['id']}", json={"decision_days_extended": None}))
    assert (changed["decision_days"], changed["decision_days_extended"]) == (60, None)
    changed = ok(admin_client.patch(f"{TYPES}/{kind['id']}", json={"decision_days": None}))
    assert (changed["decision_days"], changed["decision_days_extended"]) == (None, None)


@pytest.mark.parametrize(("days", "extended", "field"), [
    (None, 120, "decision_days_extended"), (60, 60, "decision_days_extended"), (60, 30, "decision_days_extended"), (0, None, "decision_days"),
    (731, None, "decision_days"), (60, 731, "decision_days_extended"), ("sixty", None, "decision_days"), (60.5, None, "decision_days"),
])
def test_a_type_takes_only_days_that_make_sense(admin_client, days, extended, field):
    sent = {"decision_days": days, "decision_days_extended": extended}
    kind = a_type(admin_client, None, None)
    for res in (admin_client.post(TYPES, json={"name": f"T {uid()}", **sent}), admin_client.patch(f"{TYPES}/{kind['id']}", json=sent)):
        blamed(res, field, "")


def test_the_days_cannot_be_removed_from_under_the_extension(admin_client):
    kind = a_type(admin_client)
    blamed(admin_client.patch(f"{TYPES}/{kind['id']}", json={"decision_days": None}), "decision_days_extended", "first")
    blamed(admin_client.patch(f"{TYPES}/{kind['id']}", json={"decision_days": 120}), "decision_days_extended", "more than 120")


def test_changing_a_types_days_asks_when_open_applications_move(admin_client, applicant_client):
    kind = a_type(admin_client)
    path = f"{TYPES}/{kind['id']}"
    waits, own = a_permit(admin_client, applicant_client, kind), a_permit(admin_client, applicant_client, kind)
    a_permit(admin_client, applicant_client, kind, status="issued")
    a_permit(admin_client, applicant_client)  # of another type
    ok(save(admin_client, own, decision_days=45))
    asked = question(admin_client.patch(path, json={"decision_days": 90}))
    assert asked["title"] == f"Change the decision deadline of {kind['name']}?"
    assert "1 application of this type waits for a decision, and its deadline changes too." in json.dumps(asked)
    assert clock(admin_client, waits)["days_allowed"] == 60
    ok(agree(admin_client, "PATCH", path, json={"decision_days": 90}))
    assert (clock(admin_client, waits)["days_allowed"], clock(admin_client, own)["days_allowed"]) == (90, 45)
    ok(admin_client.patch(path, json={"decision_days": 90, "description": "The same days ask nothing"}))


# ------------------------------------------------------------------ extending


def test_an_extension_moves_the_deadline(admin_client, permit):
    ok(save(admin_client, permit, extended_60_days=True, extension_notice_date="2026-03-10"))
    found = clock(admin_client, permit)
    assert (found["extended"], found["statutory_days"], found["deadline_date"]) == (True, 120, "2026-06-29")


@pytest.mark.parametrize(("sent", "field", "words"), [
    ({}, "extension_notice_date", "Enter the day"),
    ({"extension_notice_date": "2026-03-12"}, "extension_notice_date", "only once that day has come"),
    ({"extension_notice_date": "2026-02-28"}, "extension_notice_date", "count from 1 Mar 2026"),
    ({"extension_notice_date": "March 5"}, "extension_notice_date", "YYYY-MM-DD"),
    ({"extension_notice_date": "2026-03-10", "decision_days": 150}, "decision_days_extended", "must be more than 150 days"),
    ({"extension_notice_date": "2026-03-10", "decision_days": 0}, "extended_60_days", "no extended number of days"),
])
def test_an_extension_needs_a_notice_that_can_be_right(admin_client, permit, sent, field, words):
    blamed(save(admin_client, permit, extended_60_days=True, **sent), field, words)
    assert clock(admin_client, permit)["extended"] is False


def test_an_extension_is_not_lost_by_changing_the_days(admin_client, permit):
    ok(save(admin_client, permit, extended_60_days=True, extension_notice_date="2026-03-10"))
    blamed(save(admin_client, permit, decision_days=120), "decision_days_extended", "must be more than 120 days")
    ok(save(admin_client, permit, decision_days=119))
    ok(save(admin_client, permit, decision_days=150, decision_days_extended=180))
    assert clock(admin_client, permit)["statutory_days"] == 180


def test_a_type_without_an_extension_cannot_be_extended(admin_client, applicant_client):
    permit = a_permit(admin_client, applicant_client, a_type(admin_client, 60, None))
    blamed(save(admin_client, permit, extended_60_days=True, extension_notice_date="2026-03-10"), "extended_60_days", "no extended number of days")


@pytest.mark.parametrize("day", ["2026-03-01", "2026-03-11"])
def test_a_notice_on_the_first_day_or_today_counts(admin_client, permit, day):
    ok(save(admin_client, permit, extended_60_days=True, extension_notice_date=day))


def test_a_notice_after_the_deadline_extends_nothing(admin_client, applicant_client):
    late = a_permit(admin_client, applicant_client, submitted="2026-01-01")  # due March 2
    blamed(save(admin_client, late, extended_60_days=True, extension_notice_date="2026-03-03"), "extension_notice_date", "The deadline was 2 Mar 2026")
    ok(save(admin_client, late, extended_60_days=True, extension_notice_date="2026-03-02"))


def test_an_extension_from_before_these_rules_does_not_stop_other_changes(admin_client, permit):
    sql("UPDATE permits SET planning_data = %s::jsonb WHERE id = %s RETURNING id",
        json.dumps({"complete_date": "2026-03-01", "extended_60_days": True, "public_hearing_date": "2026-03-02"}), permit["id"])
    ok(save(admin_client, permit, zoning_district="R-1", extended_60_days=True, extension_notice_date="", public_hearing_date="2026-03-02"))
    assert clock(admin_client, permit)["deadline_date"] == "2026-06-29"


# ------------------------------------------------------------------ dates that cannot be, or are unlikely


@pytest.mark.parametrize("key", ["complete_date", "neighbor_notice_sent_date"])
def test_what_has_happened_is_not_a_day_to_come(admin_client, permit, key):
    blamed(save(admin_client, permit, **{key: "2026-03-12"}), key, "Choose today or an earlier date")
    ok(save(admin_client, permit, **{key: "2026-03-11"}))


@pytest.mark.parametrize("key", ["complete_date", "neighbor_notice_sent_date", "public_hearing_date", "council_hearing_date", "extension_notice_date"])
@pytest.mark.parametrize("typed", ["0026-03-05", "2026-02-30", "soon"])
def test_a_date_that_is_none_is_refused_at_its_field(admin_client, permit, key, typed):
    blamed(save(admin_client, permit, **{key: typed}), key, "")


def test_a_complete_date_before_the_application_came_in_is_asked_about(admin_client, permit):
    asked = question(save(admin_client, permit, complete_date="2026-02-28"))
    assert asked["title"] == f"Use these dates on permit {permit['permit_number']}?"
    ok(agree(admin_client, "PATCH", url(permit), json={"planning_data": {"complete_date": "2026-02-28"}}))
    ok(save(admin_client, permit, complete_date="2026-02-28", zoning_district="R-1"))  # it is saved, so it is not asked about again


@pytest.mark.parametrize(("day", "words"), [("2026-05-01", "after the deadline to decide, 30 Apr 2026"), ("2028-03-12", "more than two years away")])
def test_a_hearing_that_is_late_or_far_off_is_asked_about(admin_client, permit, day, words):
    assert words in json.dumps(question(save(admin_client, permit, public_hearing_date=day)))
    ok(agree(admin_client, "PATCH", url(permit), json={"planning_data": {"public_hearing_date": day}}))


def test_a_hearing_on_the_last_day_is_not_asked_about(admin_client, permit):
    ok(save(admin_client, permit, council_hearing_date="2026-04-30"))


@pytest.mark.parametrize(("field", "day", "asks"), [
    ("expires_at", "2026-03-10", "has passed"), ("expires_at", "2026-03-11", ""), ("expires_at", "2036-03-11", ""),
    ("expires_at", "2036-03-12", "more than 10 years away"), ("expires_at", "", ""),
    ("assessment_final_date", "2026-01-15", ""), ("assessment_final_date", "2016-03-11", ""), ("assessment_final_date", "2016-03-10", "not close to today"),
    ("assessment_final_date", "2028-03-11", ""), ("assessment_final_date", "2028-03-12", "not close to today"),
])
def test_unlikely_dates_on_the_permit_are_asked_about(admin_client, permit, field, day, asks):
    res = admin_client.patch(url(permit), json={field: day})
    if asks:
        assert asks in json.dumps(question(res))
        res = agree(admin_client, "PATCH", url(permit), json={field: day})
    assert (ok(res)[field] or "") == day
    ok(admin_client.patch(url(permit), json={field: day, "fee_amount": "$10.00"}))  # the date it has may stay


@pytest.mark.parametrize("field", ["expires_at", "assessment_final_date"])
def test_a_date_on_the_permit_is_refused_at_its_field(admin_client, permit, field):
    blamed(admin_client.patch(url(permit), json={field: "tomorrow"}), field, "YYYY-MM-DD")


def test_an_applicant_cannot_set_the_deadline(admin_client, applicant_client, permit):
    assert applicant_client.patch(url(permit), json={"planning_data": {"decision_days": 1}}).status_code == 403
    draft = a_permit(admin_client, applicant_client, status="draft")
    applicant_client.patch(f"{url(draft)}/draft", json={"planning_data": {"decision_days": 1}})
    assert clock(admin_client, draft)["days_allowed"] == 60


# ------------------------------------------------------------------ the queue, the report and the alerts


def exported(admin, permit):
    text = admin.get("/api/permits/export.csv?status=all").content.decode("utf-8-sig")
    return next(row for row in csv.DictReader(io.StringIO(text)) if row["Permit Number"] == permit["permit_number"])


def test_the_export_says_when_to_decide(admin_client, applicant_client, permit):
    assert exported(admin_client, permit)["Decide By"] == "2026-04-30"
    assert exported(admin_client, a_permit(admin_client, applicant_client, status="approved"))["Decide By"] == ""


def alerts(admin):
    return {a["record_id"]: a for a in ok(admin.get("/api/sla/alerts"))["alerts"] if a["rule_key"] == "permit_decision"}


def bell(admin):
    return {item["key"]: item for item in ok(admin.get("/api/notifications/pending"))["items"]}


def test_staff_are_warned_before_the_deadline_and_after_it(admin_client, permit, monkeypatch):
    for day, severity in (("2026-04-15", None), ("2026-04-16", "warning"), ("2026-04-30", "warning"), ("2026-05-01", "overdue")):
        set_clock(monkeypatch, f"{day}T18:00:00+00:00")
        found = alerts(admin_client).get(permit["id"])
        assert (found and found["severity"]) == severity, day
        assert {key.rsplit("-", 1)[1] for key in bell(admin_client) if key.startswith(f"permit-decision-{permit['id']}-")} == ({severity} if severity else set())
    item = bell(admin_client)[f"permit-decision-{permit['id']}-overdue"]
    assert (item["badge"], item["detail"], item["route"]) == ("Decision Overdue", "The deadline to decide was 30 Apr 2026.", f"#permits-review/{permit['id']}")


@pytest.mark.parametrize("status", ["draft", "approved", "issued", "denied", "withdrawn"])
def test_a_permit_that_waits_for_no_decision_warns_nobody(admin_client, applicant_client, status, monkeypatch):
    permit = a_permit(admin_client, applicant_client, status=status)
    set_clock(monkeypatch, "2026-06-01T18:00:00+00:00")
    assert permit["id"] not in alerts(admin_client)


def test_the_warning_days_are_a_setting_and_are_not_held_to_a_target(admin_client, permit):
    rule = "/api/sla/rules/permit_decision"
    assert "Permit Preferences" in next(r for r in ok(admin_client.get("/api/sla/rules"))["rules"] if r["rule_key"] == "permit_decision")["days_set_in"]
    assert permit["id"] not in alerts(admin_client)
    assert ok(admin_client.patch(rule, json={"warning_days": 60}))["days_set_in"]
    try:
        assert alerts(admin_client)[permit["id"]]["severity"] == "warning"
    finally:
        ok(admin_client.patch(rule, json={"warning_days": 14}))


def test_the_report_counts_the_days_of_each_type(admin_client, applicant_client):
    from app.db import pool
    from app.modules.permits.reports.operational import build_operational_report


    def counts():
        with pool.connection() as conn:
            found = build_operational_report(conn)["permits"]
        return found["statutory_overdue"], found["statutory_warning"]

    before = counts()
    a_permit(admin_client, applicant_client, submitted="2026-01-01")
    a_permit(admin_client, applicant_client, submitted="2026-01-15")
    a_permit(admin_client, applicant_client, a_type(admin_client, None, None), submitted="2026-01-01")
    assert counts() == (before[0] + 1, before[1] + 1)


# ------------------------------------------------------------------ cities from before


def test_a_clock_that_runs_keeps_its_days_when_the_city_is_upgraded(admin_client, applicant_client):
    from app.modules.permits.migrations import MIGRATIONS

    kind = a_type(admin_client, None, None)
    running, never, own = (a_permit(admin_client, applicant_client, kind) for _ in range(3))
    for permit, planning in ((running, {"complete_date": "2026-03-01", "extended_60_days": True}), (never, {"zoning_district": "R-1"}),
                             (own, {"complete_date": "2026-03-01", "decision_days": 45})):
        sql("UPDATE permits SET planning_data = %s::jsonb WHERE id = %s RETURNING id", json.dumps(planning), permit["id"])
    for _ in range(2):  # a restored backup runs it again
        sql(MIGRATIONS[0].up + "SELECT 1")
    assert clock(admin_client, running)["deadline_date"] == "2026-06-29"
    assert clock(admin_client, never)["applies"] is False
    assert clock(admin_client, own)["deadline_date"] == "2026-04-15"


@pytest.mark.parametrize(("theirs", "mine"), [
    ({"base_fee_cents": 5000}, {"base_fee_cents": None}), ({"decision_days": 90}, {"decision_days": None, "decision_days_extended": None}),
])
def test_clearing_what_somebody_else_just_changed_asks_first(admin_client, theirs, mine):
    kind = a_type(admin_client)
    ok(admin_client.patch(f"{TYPES}/{kind['id']}", json={"base_fee_cents": 4000}))
    before = next(t for t in ok(admin_client.get("/api/permits/catalog"))["types"] if t["id"] == kind["id"])
    ok(admin_client.patch(f"{TYPES}/{kind['id']}", json=theirs))
    question(admin_client.patch(f"{TYPES}/{kind['id']}", json=mine, headers=opened(before)))


def test_the_list_of_permits_shows_the_deadline_that_the_permit_shows(admin_client, permit):
    listed = next(p for p in ok(admin_client.get("/api/permits")) if p["id"] == permit["id"])
    assert listed["statutory_clock"] == clock(admin_client, permit)
    assert listed["statutory_clock"]["deadline_date"] == "2026-04-30"


def test_each_application_counts_from_the_day_it_was_sent_in_itself(admin_client, applicant_client):
    a_permit(admin_client, applicant_client, submitted="2026-02-02")
    later = a_permit(admin_client, applicant_client, submitted="2026-03-03")
    assert clock(admin_client, later)["start_date"] == "2026-03-03"
