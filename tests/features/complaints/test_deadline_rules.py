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

"""When a records request, complaint or permit counts as late, and what the list and the digest say about it."""


import pytest
from app.dates import in_words

from tests.support.complaints import staff
from tests.support.days import day
from tests.support.payments import ok, sql
from tests.support.questions import agree

DEFAULTS = [
    ("complaint_resolution", "311 / Complaint Target Resolution", "complaints", 14, 3),
    ("foia_deadline", "FOIA / Public Records Statutory Deadline", "records", 10, 3),
    ("permit_decision", "Permit Decision Deadline", "permits", 60, 14),
    ("permit_review", "Permit Review Stalled Threshold", "permits", 14, 3),
]


def noon(days):
    from app.civic_time import city_timezone

    return f"{day(days)} 12:00 {city_timezone()}"


def add_request(started, **over):
    row = {"request_number": "PRR-1", "requester_name": "Pat", "subject": "Minutes", "created_at": noon(started), **over}
    return add("public_records_requests", row)


def add_complaint(started, **over):
    return add("complaints", {"complaint_number": "C-1", "created_at": noon(started), **over})


def add_permit(touched, **over):
    return add("permits", {"permit_number": "P-1", "created_at": noon(-300), "updated_at": noon(touched), **over})


def add(table, row):
    marks = ", ".join(["%s"] * len(row))
    return sql(f"INSERT INTO {table} ({', '.join(row)}) VALUES ({marks}) RETURNING id", *row.values())[0]


def due(client):
    """How many days each listed thing has left."""
    return [a["days_remaining"] for a in ok(client.get("/api/sla/alerts"))["alerts"]]


def test_a_late_request_is_listed_with_its_details(admin_client):
    record = add_request(-12, department="Police", assigned_to="clerk")
    assert ok(admin_client.get("/api/sla/alerts"))["alerts"] == [{
        "rule_key": "foia_deadline", "module_id": "records", "record_id": record, "reference": "PRR-1", "title": "Minutes",
        "detail": "Police", "status": "submitted", "status_kind": "records_request_status", "assigned_to": "clerk", "due_date": day(-2), "days_remaining": -2,
        "severity": "overdue", "link_hash": f"#records-repo/foia?edit=request-{record}",
    }]


def test_a_late_complaint_is_listed_with_its_details(admin_client):
    record = add_complaint(-12, subject_property_address="1 Elm St", ordinance_section="5.1", assigned_to="clerk")
    listed = {
        "rule_key": "complaint_resolution", "module_id": "complaints", "record_id": record, "reference": "C-1",
        "title": "1 Elm St", "detail": "5.1", "status": "submitted", "status_kind": "complaint_status", "assigned_to": "clerk", "due_date": day(2),
        "days_remaining": 2, "severity": "warning", "link_hash": f"#complaints-manage/{record}",
    }
    assert ok(admin_client.get("/api/sla/alerts"))["alerts"] == [listed]


def test_a_stalled_permit_is_listed_with_its_details(admin_client):
    record = add_permit(-20, property_address="1 Elm St", permit_type_name="Fence")
    assert ok(admin_client.get("/api/sla/alerts"))["alerts"] == [{
        "rule_key": "permit_review", "module_id": "permits", "record_id": record, "reference": "P-1", "title": "1 Elm St",
        "detail": "Fence", "status": "submitted", "status_kind": "permit_status", "assigned_to": "", "due_date": day(-6), "days_remaining": -6,
        "severity": "overdue", "link_hash": f"#permits-review/{record}",
    }]


def test_what_is_not_filled_in_has_a_general_name(admin_client):
    add_request(-20, department="")
    add_complaint(-20)
    add_permit(-20)
    named = {a["reference"]: (a["title"], a["detail"]) for a in ok(admin_client.get("/api/sla/alerts"))["alerts"]}
    assert named == {
        "PRR-1": ("Minutes", "Public Records"), "C-1": ("311 / Code Case", "Code / 311"),
        "P-1": ("Permit Application", "Permit Review"),
    }


@pytest.mark.parametrize(("started", "own", "left"), [
    (-6, "", []), (-7, "", [3]), (-10, "", [0]), (-11, "", [-1]),
    (-30, 9, []), (-1, 1, [1]), (-11, "soon", [-1]),
])
def test_a_request_is_due_on_its_own_date_or_after_the_rules_days(admin_client, started, own, left):
    add_request(started, due_date=day(own) if isinstance(own, int) else own)
    assert due(admin_client) == left


@pytest.mark.parametrize(("started", "own", "left"), [
    (-10, {}, []), (-15, {}, [-1]),
    (-1, {"nov_compliance_deadline": 2}, [2]), (-1, {"nov_compliance_deadline": 2, "reinspection_date": 1}, [1]),
    (-15, {"nov_compliance_deadline": 30}, [-1]),
])
def test_a_complaint_is_due_on_the_first_of_its_dates(admin_client, started, own, left):
    add_complaint(started, **{name: day(days) for name, days in own.items()})
    assert due(admin_client) == left


def test_finished_work_is_never_late(admin_client):
    for add_one, prefix, finished in [
        (add_request, "request", ("fulfilled", "denied")), (add_complaint, "complaint", ("resolved", "dismissed")),
        (add_permit, "permit", ("draft", "approved", "issued", "closed", "denied")),
    ]:
        for status in finished:
            add_one(-90, status=status, **{f"{prefix}_number": status})
    assert due(admin_client) == []


def test_the_most_urgent_comes_first(admin_client):
    add_request(-9)
    add_complaint(-20)
    add_permit(-30)
    assert due(admin_client) == [-16, -6, 1]


def test_a_rule_that_is_off_lists_nothing(admin_client):
    add_request(-20)
    ok(admin_client.patch("/api/sla/rules/foia_deadline", json={"enabled": False}))
    answer = ok(admin_client.get("/api/sla/alerts"))
    assert (answer["alerts"], answer["summary"]["by_rule"]["foia_deadline"]) == ([], {"overdue": 0, "warning": 0})


def test_requests_that_are_switched_off_are_not_late(admin_client):
    add_request(-20)
    ok(admin_client.patch("/api/modules/admin/records", json={"features": {"foia_requests": False}}))
    answer = ok(admin_client.get("/api/sla/alerts"))
    assert (answer["alerts"], answer["summary"]["by_rule"]["foia_deadline"]) == ([], {"overdue": 0, "warning": 0})
    assert "foia_deadline" in {r["rule_key"] for r in ok(staff(admin_client.app, "records.manage").get("/api/sla/rules"))["rules"]}


def test_a_city_starts_with_these_rules_and_keeps_its_changes(admin_client):
    from app import startup

    def rules():
        found = ok(admin_client.get("/api/sla/rules"))["rules"]
        assert all(r["enabled"] and r["auto_escalate"] and r["escalation_email"] == "" for r in found)
        return [(r["rule_key"], r["label"], r["module_id"], r["target_days"], r["warning_days"]) for r in found]

    assert rules() == DEFAULTS
    sql("DELETE FROM core_sla_rules WHERE rule_key = 'permit_review'")
    ok(admin_client.patch("/api/sla/rules/foia_deadline", json={"target_days": 5, "warning_days": 1}))
    startup.bootstrap_tenant_schema("default", "public")
    assert rules() == [DEFAULTS[0], (*DEFAULTS[1][:3], 5, 1), *DEFAULTS[2:]]


def test_whoever_manages_the_settings_sees_the_rules_of_modules_that_are_off(admin_client):
    sql("UPDATE core_modules SET enabled = FALSE WHERE module_id = 'permits'")
    assert len(ok(admin_client.get("/api/sla/rules"))["rules"]) == len(DEFAULTS)
    assert ok(admin_client.patch("/api/sla/rules/permit_review", json={"target_days": 20}))["target_days"] == 20
    assert ok(staff(admin_client.app, "permits.manage").get("/api/sla/rules"))["rules"] == []


def test_other_people_do_not_see_deadlines(admin_client, anon_client):
    other = staff(admin_client.app, "blog.manage")
    for path in ("rules", "alerts"):
        assert anon_client.get(f"/api/sla/{path}").status_code == 401
        assert other.get(f"/api/sla/{path}").status_code == 403
    assert admin_client.patch("/api/sla/rules/no_such", json={"target_days": 5}).status_code == 404


def test_the_digest_names_what_is_late(admin_client, monkeypatch):
    from app import sla

    sent = []
    monkeypatch.setattr(sla, "send_direct_email", lambda _to, subject, body, **_: sent.append((subject, body)) or 1)
    monkeypatch.setattr(sla, "send_notification_email", lambda _event, subject, body, **_: sent.append((subject, body)) or 1)
    add_request(-12)
    add_request(-8, request_number="PRR-2", subject="Budget")
    add_permit(-20)
    ok(admin_client.patch("/api/sla/rules/foia_deadline", json={"escalation_email": "chief@example.com"}))
    ok(agree(admin_client, "POST", "/api/sla/run-digest"))
    line = "• FOIA / Public Records Statutory Deadline: 1 overdue, 1 approaching deadline"
    assert sent == [
        (
            "SLA Escalation: FOIA / Public Records Statutory Deadline (1 overdue)",
            f"{line}\n\n  - [OVERDUE] PRR-1 — Minutes (Due {in_words(day(-2))}, -2d)\n  - [WARNING] PRR-2 — Budget (Due {in_words(day(2))}, 2d)",
        ),
        (
            "Daily SLA & Overdue Escalation Digest (2 overdue)",
            f"Cross-module SLA & deadline summary:\n\n{line}\n"
            "• Permit Review Stalled Threshold: 1 overdue, 0 approaching deadline",
        ),
    ]


def test_a_rule_that_is_not_there_is_not_changed(admin_client):
    assert admin_client.patch("/api/sla/rules/nothing", json={"target_days": 5, "warning_days": 9}).status_code == 404
