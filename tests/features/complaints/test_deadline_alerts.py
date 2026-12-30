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


"""Alerts and escalation mail about records requests, complaints and permits that are running late."""

import pytest

from tests.support.complaints import limit_rates, staff
from tests.support.payments import ok, sql
from tests.support.questions import agree

RULES = {"records": {"foia_deadline"}, "complaints": {"complaint_resolution"}, "permits": {"permit_review", "permit_decision"}}
LATE = {
    "records": "public_records_requests (request_number, created_at, requester_name, subject) SELECT 'LATE-' || n, {ago}, 'Pat', 'Minutes'",
    "complaints": "complaints (complaint_number, created_at) SELECT 'LATE-' || n, {ago}",
    "permits": "permits (permit_number, updated_at) SELECT 'LATE-' || n, {ago}",
}


def add_late(*modules, count=1):
    for module in modules:
        sql(f"INSERT INTO {LATE[module].format(ago="now() - interval '60 days'")} FROM generate_series(1, %s) n", count)


def turn_off(module):
    sql("UPDATE core_modules SET enabled = FALSE WHERE module_id = %s", module)


def alerts(client):
    """The modules with alerts, and the rules counted in the summary."""
    out = ok(client.get("/api/sla/alerts"))
    return {a["module_id"] for a in out["alerts"]}, set(out["summary"]["by_rule"])


def rules(client):
    return {r["rule_key"] for r in ok(client.get("/api/sla/rules"))["rules"]}


@pytest.fixture()
def mail(monkeypatch):
    """Escalation mail as (recipients, subject). Mail to staff groups has the event as its recipient."""
    from app import sla

    sent = []
    monkeypatch.setattr(sla, "send_direct_email", lambda to, subject, body, **_: sent.append((to, subject)) or len(to))
    monkeypatch.setattr(sla, "send_notification_email", lambda event, subject, body, **_: sent.append((event, subject)) or 1)
    return sent


@pytest.mark.parametrize("module", RULES)
def test_staff_see_only_the_deadlines_of_their_own_modules(admin_client, api_app, module):
    add_late(*RULES)
    clerk = staff(api_app, f"{module}.manage")
    assert alerts(clerk) == ({module}, RULES[module])
    assert rules(clerk) == RULES[module]
    assert alerts(admin_client) == (set(RULES), set().union(*RULES.values()))
    assert rules(admin_client) == set().union(*RULES.values())


@pytest.mark.parametrize("module", RULES)
def test_a_module_that_is_off_has_no_deadlines(admin_client, api_app, module):
    add_late(*RULES)
    clerk = staff(api_app, *(f"{name}.manage" for name in RULES))
    turn_off(module)
    left = {name: rule for name, rule in RULES.items() if name != module}
    assert alerts(admin_client) == (set(left), set().union(*left.values()))
    assert rules(clerk) == set().union(*left.values())


def test_the_digest_leaves_out_a_module_turned_off_meanwhile(admin_client, mail, monkeypatch):
    from app import sla

    add_late("complaints")
    find = sla.evaluate_sla_alerts

    def find_then_turn_off(conn):
        found = find(conn)
        turn_off("complaints")
        return found

    monkeypatch.setattr(sla, "evaluate_sla_alerts", find_then_turn_off)
    out = ok(agree(admin_client, "POST", "/api/sla/run-digest"))
    assert (out["overdue_count"], out["summary"], mail) == (1, [], [])


@pytest.mark.parametrize("module", RULES)
def test_at_most_five_hundred_late_cases_are_read_at_once(admin_client, module):
    add_late(module, count=501)
    assert ok(admin_client.get("/api/sla/alerts"))["summary"]["overdue"] == 500


def test_the_digest_goes_to_the_rules_addresses_and_to_staff_who_chose_it(admin_client, mail):
    add_late("complaints")
    # An address saved before addresses were checked is skipped.
    sql("UPDATE core_sla_rules SET escalation_email = 'chief@example.com, broken@, clerk@example.com' WHERE rule_key = 'complaint_resolution'")
    out = ok(agree(admin_client, "POST", "/api/sla/run-digest"))
    assert [to for to, _ in mail] == [["chief@example.com", "clerk@example.com"], "sla_digest"]
    assert all("1 overdue" in subject for _, subject in mail)
    assert (out["sent"], out["recipient_count"], out["emailed_rules"]) == (True, 3, ["complaint_resolution"])


@pytest.mark.parametrize(("given", "status", "kept"), [
    ("chief@example.com,clerk@example.com", 200, "chief@example.com, clerk@example.com"),
    ("chief@example.com, broken@", 422, ""),
])
def test_escalation_addresses_are_checked_when_saved(admin_client, given, status, kept):
    res = admin_client.patch("/api/sla/rules/permit_review", json={"escalation_email": given})
    assert res.status_code == status, res.text
    assert sql("SELECT escalation_email FROM core_sla_rules WHERE rule_key = 'permit_review'") == (kept,)


def test_the_digest_can_be_sent_once_in_five_minutes(admin_client, mail, monkeypatch):
    from app import sla

    add_late("complaints")
    limit_rates(monkeypatch)
    monkeypatch.setattr(sla, "is_set_up", lambda conn: True)
    monkeypatch.setattr(sla, "resolve_event_recipients", lambda conn, event: [])
    ok(admin_client.post("/api/sla/run-digest"))
    mail.clear()
    # It told nobody, so it does not count once somebody is chosen.
    monkeypatch.setattr(sla, "resolve_event_recipients", lambda conn, event: ["clerk@example.com"])
    assert [agree(admin_client, "POST", "/api/sla/run-digest").status_code for _ in range(2)] == [200, 429]
    assert len(mail) == 1


@pytest.mark.parametrize(("sent", "status"), [
    ({"target_days": 10, "warning_days": 10}, 400), ({"warning_days": 14}, 400), ({"target_days": 3}, 400),
    ({"target_days": 10, "warning_days": 9}, 200), ({"warning_days": 13}, 200), ({"enabled": False}, 200),
])
def test_a_warning_starts_after_the_case_does(admin_client, sent, status):
    sql("UPDATE core_sla_rules SET target_days = 14, warning_days = 3 WHERE rule_key = 'permit_review'")
    res = admin_client.patch("/api/sla/rules/permit_review", json=sent)
    assert res.status_code == status, res.text
    if status == 400:
        assert res.json()["detail"][0]["loc"] == ["body", "warning_days"]


def test_a_rule_saved_with_a_long_warning_can_still_be_turned_off(admin_client):
    sql("UPDATE core_sla_rules SET target_days = 5, warning_days = 30 WHERE rule_key = 'permit_review'")
    ok(admin_client.patch("/api/sla/rules/permit_review", json={"enabled": False}))


@pytest.mark.parametrize(("rule", "chosen", "people"), [
    ("chief@example.com, Clerk@example.com", ["clerk@example.com", "sam@example.com"], "3 people"),
    ("chief@example.com, broken@", [], "1 person"),
    ("", [], None),
])
def test_the_digest_asks_with_the_number_of_people_who_get_it(admin_client, mail, monkeypatch, rule, chosen, people):
    from app import sla

    add_late("complaints")
    sql("UPDATE core_sla_rules SET escalation_email = %s, auto_escalate = TRUE WHERE rule_key = 'complaint_resolution'", rule)
    monkeypatch.setattr(sla, "resolve_event_recipients", lambda conn, event: chosen)
    monkeypatch.setattr(sla, "is_set_up", lambda conn: True)
    res = admin_client.post("/api/sla/run-digest")
    if people is None:
        return ok(res)
    assert res.status_code == 409 and f" to {people} now?" in res.json()["question"]["title"] and mail == []
    ok(agree(admin_client, "POST", "/api/sla/run-digest"))
    assert mail


def test_the_digest_asks_nothing_about_people_who_would_get_nothing(admin_client, mail, monkeypatch):
    from app import sla

    monkeypatch.setattr(sla, "is_set_up", lambda conn: True)
    monkeypatch.setattr(sla, "resolve_event_recipients", lambda conn, event: ["clerk@example.com"])
    sql("UPDATE core_sla_rules SET escalation_email = 'chief@example.com', auto_escalate = FALSE")
    assert ok(admin_client.post("/api/sla/run-digest"))["sent"] is False  # nothing is late
    add_late("complaints")
    monkeypatch.setattr(sla, "resolve_event_recipients", lambda conn, event: [])
    ok(admin_client.post("/api/sla/run-digest"))  # something is late, but its rule tells nobody
    assert mail == []
