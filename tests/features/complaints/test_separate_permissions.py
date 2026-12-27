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


"""Cases, work orders, deleting for good and the 311 settings are each a permission of their own."""

import json

import pytest

from tests.support.complaints import file_complaint, staff
from tests.support.payments import ok, sql
from tests.support.questions import agree

BASE = "/api/complaints"
ALERTS = "/api/integrations/notifications/complaints"


def order(admin):
    return ok(admin.post(f"{BASE}/work-orders", json={"description": "Pothole", "location": "12 Elm St"}), 201)


def menu(client):
    groups = [g for m in ok(client.get("/api/modules"))["modules"] for g in m["nav_groups"] if g["id"] == "complaints-staff"]
    return [item["section"] for g in groups for item in g["items"]]


def test_a_crew_leader_runs_work_orders_and_sees_no_cases(api_app, admin_client):
    case, job = file_complaint(admin_client, ""), order(admin_client)
    crew = staff(api_app, "complaints.work_orders")
    assert [o["id"] for o in ok(crew.get(f"{BASE}/work-orders"))] == [job["id"]]
    assert ok(crew.patch(f"{BASE}/work-orders/{job['id']}", json={"status": "in_progress"}))["status"] == "in_progress"
    ok(crew.post(f"{BASE}/assets", json={"name": "Pump"}), 201)
    assert crew.get(BASE).status_code == crew.get(f"{BASE}/{case['id']}").status_code == 403


def test_an_investigator_works_on_cases_and_not_on_work_orders(api_app, admin_client):
    case, job = file_complaint(admin_client, ""), order(admin_client)
    officer = staff(api_app, "complaints.manage")
    assert ok(officer.patch(f"{BASE}/{case['id']}", json={"status": "investigating"}))["status"] == "investigating"
    assert officer.get(f"{BASE}/work-orders").status_code == 403
    assert officer.patch(f"{BASE}/work-orders/{job['id']}", json={"status": "completed"}).status_code == 403


def test_deleting_for_good_takes_its_own_permission_and_the_one_for_the_record(api_app, admin_client):
    job, asset = order(admin_client), ok(admin_client.post(f"{BASE}/assets", json={"name": "Pump"}), 201)
    urls = [f"{BASE}/work-orders/{job['id']}", f"{BASE}/assets/{asset['id']}"]
    for lacking in (staff(api_app, "complaints.work_orders", "complaints.manage"), staff(api_app, "complaints.delete", "complaints.manage")):
        assert [lacking.delete(url).status_code for url in urls] == [403, 403]
    assert sql("SELECT (SELECT count(*) FROM public_works_orders), (SELECT count(*) FROM municipal_assets)") == (1, 1)
    trusted = staff(api_app, "complaints.work_orders", "complaints.delete")
    for url in urls:
        ok(agree(trusted, "DELETE", url))


def test_only_the_settings_permission_changes_settings_and_alerts(api_app):
    everything_else = staff(api_app, "complaints.manage", "complaints.work_orders", "complaints.delete")
    chooser = staff(api_app, "complaints.settings")
    settings, rules = {"max_compliance_days": 45}, {"rules": {"complaints_work_order": {"extra_emails": "crew@example.com"}}}
    assert everything_else.put(f"{BASE}/settings", json=settings).status_code == 403
    assert everything_else.get(ALERTS).status_code == everything_else.put(ALERTS, json=rules).status_code == 403
    assert ok(chooser.put(f"{BASE}/settings", json=settings))["max_compliance_days"] == 45
    ok(chooser.put(ALERTS, json=rules))
    assert ok(chooser.get(ALERTS))["rules"]["complaints_work_order"]["extra_emails"] == "crew@example.com"
    assert chooser.get("/api/integrations/notifications/permits").status_code == 403


@pytest.mark.parametrize(("permission", "badges"), [
    ("complaints.manage", {"New Complaint"}), ("complaints.work_orders", {"311 / Work Order"}), ("complaints.settings", set()),
])
def test_the_bell_shows_only_the_work_a_person_does(api_app, admin_client, permission, badges):
    file_complaint(admin_client, "")
    sql("UPDATE complaints SET status = 'submitted'")
    order(admin_client)
    items = ok(staff(api_app, permission).get("/api/notifications/pending"))["items"]
    assert {i["badge"] for i in items} & {"New Complaint", "311 / Work Order"} == badges


@pytest.mark.parametrize(("permission", "sections"), [
    ("complaints.manage", ["complaints-manage"]),
    ("complaints.work_orders", ["complaints-manage/work_orders", "complaints-manage/assets"]),
    ("complaints.settings", ["preferences-complaints"]),
    ("complaints.log", []),
])
def test_the_menu_offers_only_what_a_person_can_open(api_app, permission, sections):
    assert menu(staff(api_app, permission)) == sections


def test_staff_who_managed_complaints_keep_work_orders(admin_client):
    from app.db import pool
    from app.migrations import MIGRATIONS

    given = {
        "cases": ["complaints.manage"], "both": ["complaints.manage", "complaints.work_orders"], "permits": ["permits.manage"],
    }
    for name, permissions in given.items():
        sql("INSERT INTO users (username, password_hash, role, permissions) VALUES (%s, 'x', 'non_admin_staff', %s::jsonb)",
            name, json.dumps(permissions))
    upgrade, = [m for m in MIGRATIONS if m.name == "work_order_permission"]
    with pool.connection() as conn:
        upgrade.apply(conn)
    kept = {name: sorted(sql("SELECT permissions FROM users WHERE username = %s", name)[0]) for name in given}
    both = ["complaints.manage", "complaints.work_orders"]
    assert kept == {"cases": both, "both": both, "permits": ["permits.manage"]}
