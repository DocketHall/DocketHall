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

"""Which permits wait for the city: in the queue and its export, Action Items and deadline alerts."""

import csv
import io
import json
from datetime import timedelta

import pytest
from tests.support.payments import make_permit, ok, sql, uid
from tests.support.permits import set_status, sign_up
from tests.support.questions import agree
from tests.support.paths import REPO

CASES = json.loads((REPO / "tests/fixtures/permit_queue_filters.json").read_text(encoding="utf-8"))
FILTERS = ("needs_action", "waiting_on_me", "outstanding_review", "statutory_clock", "expiring", "annual_license")


def a_type_with(days):
    """A permit type with this many days to decide."""
    return sql("INSERT INTO permit_types (name, decision_days) VALUES (%s, %s) RETURNING id", f"Type {uid()}", days)[0]


def a_permit_like(case, me):
    """A permit with only what the case names."""
    from app.values.civic_time import city_today

    expires = city_today() + timedelta(days=case["expires_in"]) if "expires_in" in case else None
    who = {"me": me, "other": "somebody_else", "": ""}
    number = f"Q-{uid()}"
    permit = sql(
        "INSERT INTO permits (permit_number, status, assigned_to, permit_kind, planning_data, expires_at, permit_type_id) "
        "VALUES (%s, %s, %s, %s, %s::jsonb, %s, %s) RETURNING id",
        number, case["status"], who[case.get("assigned_to", "")], case.get("kind", "construction"),
        json.dumps({key: case[key] for key in ("complete_date", "decision_days") if key in case}), expires, a_type_with(case.get("type_days")),
    )[0]
    for step in case.get("steps", []):
        sql("INSERT INTO permit_workflow_steps (permit_id, step_name, department, assigned_to, status) VALUES (%s, 'Look', %s, %s, %s)",
            permit, step["department"], who[step["assigned_to"]], step["status"])
    return number


def test_each_filter_exports_what_the_queue_shows(admin_client):
    me = ok(admin_client.get("/api/me"))["username"]
    numbers = {case["case"]: a_permit_like(case["permit"], me) for case in CASES}
    for name in FILTERS:
        text = admin_client.get(f"/api/permits/export.csv?status={name}").content.decode("utf-8-sig")
        exported = {row["Permit Number"] for row in csv.DictReader(io.StringIO(text))}
        assert {case for case, number in numbers.items() if number in exported} == {c["case"] for c in CASES if name in c["filters"]}, name


def keys(client):
    return {item["key"] for item in ok(client.get("/api/notifications/pending"))["items"]}


def test_a_permit_in_review_that_nobody_has_is_in_action_items(admin_client, applicant_client, api_app):
    """It was in the queue and the deadline alerts, and Action Items said nothing."""
    clerk = sign_up(api_app, "non_admin_staff", "permits.manage")
    permit, other = (make_permit(admin_client, applicant_client) for _ in range(2))
    sql("UPDATE permit_workflow_steps SET status = 'in_progress', assigned_to = 'somebody' WHERE permit_id = %s", other["id"])
    unassigned = f"permit-unassigned-{permit['id']}"
    sql("UPDATE permit_workflow_steps SET status = 'in_progress', assigned_to = '', department = 'Zoning' WHERE permit_id = %s", permit["id"])
    sql("UPDATE permits SET assigned_to = '' WHERE id = %s", permit["id"])
    assert unassigned not in keys(clerk) and f"permit-submitted-{permit['id']}" in keys(clerk)
    set_status(permit, "under_review")
    assert unassigned in keys(clerk) and f"permit-submitted-{permit['id']}" not in keys(clerk)
    # The person whose department it is has it once already.
    sql("UPDATE users SET title = 'Zoning' WHERE id = %s", clerk.user["id"])
    assert unassigned not in keys(clerk)
    sql("UPDATE users SET title = '' WHERE id = %s", clerk.user["id"])

    sql("UPDATE permits SET assigned_to = 'somebody' WHERE id = %s", permit["id"])
    assert unassigned not in keys(clerk)
    sql("UPDATE permits SET assigned_to = '' WHERE id = %s", permit["id"])
    sql("UPDATE permit_workflow_steps SET assigned_to = 'somebody' WHERE permit_id = %s", permit["id"])
    assert unassigned not in keys(clerk)
    sql("UPDATE permit_workflow_steps SET status = 'approved' WHERE permit_id = %s", permit["id"])
    assert unassigned in keys(clerk)  # nor does the other permit's step count for this one
    set_status(permit, "approved")
    assert unassigned not in keys(clerk)


@pytest.mark.parametrize(("status", "late"), [
    ("draft", False), ("submitted", True), ("under_review", True), ("needs_info", True), ("approved", False), ("closed", False),
])
def test_only_an_undecided_permit_is_late(admin_client, applicant_client, status, late):
    permit = make_permit(admin_client, applicant_client)
    sql("UPDATE permits SET status = %s, updated_at = now() - %s WHERE id = %s", status, timedelta(days=60), permit["id"])
    alerts = ok(admin_client.get("/api/sla/alerts"))["alerts"]
    assert (permit["id"] in [a["record_id"] for a in alerts if a["rule_key"] == "permit_review"]) == late


def test_only_the_longest_waiting_unassigned_permits_are_listed_past_the_limit(api_app, monkeypatch):
    from app.registry import notification_items

    monkeypatch.setattr(notification_items, "MOST_OF_A_KIND", 3)
    clerk = sign_up(api_app, "non_admin_staff", "permits.manage")
    permits = []

    def listed():
        found = ok(clerk.get("/api/notifications/pending"))
        return {i["key"] for i in found["items"] if i["badge"] == "Nobody Assigned"}, found["at_least"]

    for days in (1, 2, 3):
        number = a_permit_like({"status": "under_review"}, "")
        permits += sql("UPDATE permits SET updated_at = now() - make_interval(days => %s) WHERE permit_number = %s RETURNING id", days, number)
    assert listed() == ({f"permit-unassigned-{i}" for i in permits}, False)
    number = a_permit_like({"status": "under_review"}, "")
    permits += sql("UPDATE permits SET updated_at = now() - interval '4 days' WHERE permit_number = %s RETURNING id", number)
    assert listed() == ({f"permit-unassigned-{i}" for i in permits[1:]}, True)


def test_a_permit_nobody_was_given_can_be_resolved(api_app):
    clerk = sign_up(api_app, "non_admin_staff", "permits.manage")
    a_permit_like({"status": "under_review"}, "")
    (item,) = [i for i in ok(clerk.get("/api/notifications/pending"))["items"] if i["badge"] == "Nobody Assigned"]
    ok(agree(clerk, "POST", "/api/notifications/resolve-all", json={"item_keys": [item["key"]]}))
    assert item["key"] not in [i["key"] for i in ok(clerk.get("/api/notifications/pending"))["items"]]
