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

"""What is done to one complaint, work order or asset leaves the others alone."""

from datetime import date, timedelta

import pytest

from app.values.civic_time import city_today

from tests.support.complaints import attach, audits, file_complaint, say, staff
from tests.support.payments import ok, sql
from tests.support.questions import agree
from tests.support.rows import add_row, column

ORDERS = "/api/complaints/work-orders"
ASSETS = "/api/complaints/assets"


def visit(admin, complaint, **fields):
    return ok(admin.post(f"/api/complaints/{complaint['id']}/reinspections", json=fields), 201)


def revisit_date(complaint):
    return str(sql("SELECT reinspection_date FROM complaints WHERE id = %s", complaint["id"])[0] or "")


@pytest.mark.parametrize(("asked", "kept"), [("carrier pigeon", "written"), ("oral", "written"), (" Written ", "written")])
def test_a_resident_cannot_choose_how_the_city_says_it_heard(anon_client, asked, kept):
    complaint = file_complaint(anon_client, intake_channel=asked)
    assert sql("SELECT intake_channel FROM complaints WHERE id = %s", complaint["id"])[0] == kept


def test_a_filers_file_is_named_by_their_own_complaint(anon_client):
    hidden = file_complaint(anon_client, is_anonymous=True)
    named = file_complaint(anon_client, complainant_name="Pat")
    for complaint in (named, hidden):  # the named one first, while the anonymous one is still the first row stored
        ok(attach(anon_client, complaint, upload_token=complaint["upload_token"]))

    def uploader(complaint):
        return sql("SELECT uploaded_by FROM complaint_documents WHERE complaint_id = %s", complaint["id"])[0]

    assert (uploader(hidden), uploader(named)) == ("anonymous", "public")


def test_a_file_is_changed_only_through_its_own_complaint(admin_client, applicant_client):
    mine, other = file_complaint(applicant_client), file_complaint(applicant_client)
    ok(attach(admin_client, mine))
    number = sql("SELECT id FROM complaint_documents")[0]
    assert admin_client.delete(f"/api/complaints/{other['id']}/documents/{number}").status_code == 404
    ok(agree(admin_client, "DELETE", f"/api/complaints/{mine['id']}/documents/{number}"))


def test_each_complaint_has_its_own_message_limit(applicant_client):
    busy, quiet = file_complaint(applicant_client), file_complaint(applicant_client)
    sql("INSERT INTO complaint_messages (complaint_id, sender_username, sender_role, body) "
        "SELECT %s, 'pat', 'applicant', 'Hello' FROM generate_series(1, 50)", busy["id"])
    ok(say(applicant_client, quiet), 201)


def test_staff_are_named_in_the_history_beside_resident_accounts(api_app, admin_client, applicant_client):
    complaint = file_complaint(applicant_client)
    ok(admin_client.patch(f"/api/complaints/{complaint['id']}", json={"status": "investigating"}))
    clerk = staff(api_app, "complaints.manage")
    history = ok(clerk.get(f"/api/complaints/{complaint['id']}"))["activity"]
    assert "admin" in [entry["actor_username"] for entry in history]


def test_extending_a_date_moves_only_that_case(admin_client, anon_client):
    mine, other = file_complaint(anon_client), file_complaint(anon_client)
    first, later = city_today() + timedelta(days=10), city_today() + timedelta(days=20)
    for complaint in (mine, other):
        visit(admin_client, complaint, inspect_date=first.isoformat())
    visit(admin_client, mine, outcome="extended", inspect_date=later.isoformat())
    assert (revisit_date(mine), revisit_date(other)) == (later.isoformat(), first.isoformat())


def test_only_a_visit_that_was_there_is_logged_as_deleted(admin_client, anon_client):
    complaint = file_complaint(anon_client)
    number = visit(admin_client, complaint, inspect_date="2099-01-01")["reinspections"][0]["id"]
    url = f"/api/complaints/{complaint['id']}/reinspections"
    ok(admin_client.delete(f"{url}/999999"))
    ok(admin_client.delete(f"/api/complaints/{file_complaint(anon_client)['id']}/reinspections/{number}"))  # not that case's
    assert audits("complaints.reinspection_deleted") == []
    assert ok(agree(admin_client, "DELETE", f"{url}/{number}"))["reinspections"] == []
    assert len(audits("complaints.reinspection_deleted")) == 1


def test_a_case_without_dates_is_not_overdue(anon_client):
    from app.db import pool
    from app.modules.complaints.queries import case_totals

    today = date(2026, 6, 15)
    undated, due, late = (file_complaint(anon_client) for _ in range(3))
    sql("UPDATE complaints SET nov_compliance_deadline = '2026-06-15' WHERE id = %s", due["id"])
    sql("UPDATE complaints SET reinspection_date = '2026-06-14' WHERE id = %s", late["id"])
    with pool.connection() as conn:
        assert case_totals(conn, today).overdue == 1


def test_work_orders_come_a_page_at_a_time(admin_client):
    for _ in range(3):
        ok(admin_client.post(ORDERS, json={"description": "Hole"}), 201)
    res = admin_client.get(ORDERS, params={"limit": 2})
    assert (len(ok(res)), res.headers["X-Has-More"]) == (2, "true")


def test_an_order_cannot_name_a_complaint_that_is_not_there(admin_client, anon_client):
    file_complaint(anon_client)
    res = admin_client.post(ORDERS, json={"description": "Hole", "source_complaint_id": 999999})
    assert (res.status_code, res.json()["detail"]) == (400, "Referenced complaint not found")


def make_asset(admin, name, **fields):
    return ok(admin.post(ASSETS, json={"name": name, **fields}), 201)


def test_an_order_takes_the_tag_of_the_asset_it_names(admin_client):
    make_asset(admin_client, "Hydrant", asset_tag="H-1")
    pump = make_asset(admin_client, "Pump", asset_tag="P-2")
    order = ok(admin_client.post(ORDERS, json={"description": "Leak", "asset_record_id": pump["id"]}), 201)
    assert order["asset_id"] == "P-2"


def test_an_asset_counts_as_maintained_only_when_its_order_is_completed(admin_client):
    asset = make_asset(admin_client, "Hydrant")["id"]
    order = ok(admin_client.post(ORDERS, json={"description": "Leak", "asset_record_id": asset}), 201)

    def dates():
        return sql("SELECT last_maintained_at, next_maintenance_due FROM municipal_assets WHERE id = %s", asset)

    ok(admin_client.patch(f"{ORDERS}/{order['id']}", json={"priority": "high"}))
    assert dates() == (None, None)
    ok(admin_client.patch(f"{ORDERS}/{order['id']}", json={"status": "completed"}))
    assert dates() == (city_today(), None)  # without an interval, no next date


def test_maintenance_is_ordered_for_assets_that_are_due_on_a_schedule(admin_client):
    due = make_asset(admin_client, "Due today", maintenance_interval_days=30)["id"]
    unscheduled = make_asset(admin_client, "No schedule")["id"]
    sql("UPDATE municipal_assets SET next_maintenance_due = %s WHERE id IN (%s, %s)", city_today(), due, unscheduled)
    made = ok(admin_client.post(f"{ASSETS}/generate-pm-orders"))["work_orders"]
    assert [order["asset_record_id"] for order in made] == [due]


def test_a_visit_is_planned_only_for_its_own_case(admin_client, anon_client):
    mine, other = file_complaint(anon_client), file_complaint(anon_client)
    date = (city_today() + timedelta(days=10)).isoformat()
    visit(admin_client, mine, outcome="scheduled", inspect_date=date)
    assert (revisit_date(mine), revisit_date(other)) == (date, "")


def test_no_maintenance_is_ordered_for_a_retired_asset(admin_client):
    make_asset(admin_client, "Old pump", maintenance_interval_days=30)
    sql("UPDATE municipal_assets SET next_maintenance_due = '2020-01-01', status = 'retired'")
    ok(admin_client.post("/api/complaints/assets/generate-pm-orders"))
    assert sql("SELECT count(*) FROM public_works_orders")[0] == 0


def test_deleting_an_order_or_an_asset_leaves_the_others(admin_client):
    for url, table in ((ORDERS, "public_works_orders"), (ASSETS, "municipal_assets")):
        kept, gone = (ok(admin_client.post(url, json={"description": "Leak", "name": "Pump"}), 201)["id"] for _ in range(2))
        ok(agree(admin_client, "DELETE", f"{url}/{gone}"))
        assert column(table, "id") == [kept]


def test_each_order_shows_its_own_photo(api_client):
    from app.db import pool
    from app.modules.complaints.work_order_queries import order_photo

    orders = [add_row("public_works_orders", work_order_number=f"WO-{n}", description="Leak", photo_object_key=f"key-{n}") for n in range(2)]
    with pool.connection() as conn:
        assert [order_photo(conn, order)["photo_object_key"] for order in orders] == ["key-0", "key-1"]
        assert order_photo(conn, add_row("public_works_orders", work_order_number="WO-2", description="No photo")) is None


def test_an_asset_waits_for_its_open_order_and_not_for_one_that_is_done(admin_client):
    waiting, done = (make_asset(admin_client, name, maintenance_interval_days=30)["id"] for name in ("Hydrant", "Pump"))
    sql("UPDATE municipal_assets SET next_maintenance_due = '2020-01-01'")
    for asset, status in ((waiting, "in_progress"), (done, "completed")):
        add_row("public_works_orders", work_order_number=f"WO-{asset}", description="Leak", asset_record_id=asset, status=status)
    made = ok(admin_client.post(f"{ASSETS}/generate-pm-orders"))["work_orders"]
    assert [order["asset_record_id"] for order in made] == [done]


def test_only_the_asset_that_was_worked_on_counts_as_maintained(api_client):
    from app.db import pool
    from app.modules.complaints.work_order_queries import mark_maintained

    _, pump = (add_row("municipal_assets", asset_tag=tag, name=tag) for tag in ("Hydrant", "Pump"))
    with pool.connection() as conn:
        mark_maintained(conn, pump)
    assert column("municipal_assets", "last_maintained_at") == [None, city_today()]


def test_a_change_marks_and_counts_only_its_own_case(api_client):
    from app.db import pool
    from app.modules.complaints.queries import case_counts, count_documents, touch_case

    day = date(2026, 6, 15)
    fields = {"updated_at": "2020-01-02", "nov_compliance_deadline": "2026-06-14"}
    mine, other = (add_row("complaints", complaint_number=f"C-{status}", status=status, **fields) for status in ("notice_of_violation", "resolved"))
    add_row("complaint_documents", complaint_id=other, filename="a.txt", object_key="k")
    sql("UPDATE complaints SET created_at = '2020-01-02', resolved_at = '2020-01-04' WHERE id = %s", other)
    with pool.connection() as conn:
        touch_case(conn, mine)
        assert [count_documents(conn, case) for case in (mine, other)] == [0, 1]
        counts = case_counts(conn, day)
    assert (counts["overdue_nov_count"], counts["avg_resolution_days"]) == (1, 2)
    assert [changed.year == 2020 for changed in column("complaints", "updated_at")] == [False, True]


def test_what_belongs_to_a_case_is_read_for_the_cases_asked_for(api_client):
    from app.db import pool
    from app.modules.complaints import queries

    cases = [add_row("complaints", complaint_number=f"C-{n}") for n in range(2)]
    for case in cases:
        add_row("complaint_messages", complaint_id=case, body="Hello")
        add_row("complaint_activity_log", complaint_id=case, action="Filed")
        add_row("complaint_documents", complaint_id=case, filename="a.txt", object_key="k")
        add_row("complaint_reinspections", complaint_id=case)
    with pool.connection() as conn:
        for rows in (queries.message_rows(conn, cases[1:], True), queries.activity_rows(conn, cases[1:], True),
                     queries.document_rows(conn, cases[1:], True, True, ""), queries.reinspection_rows(conn, cases[1:])):
            assert [row["complaint_id"] for row in rows] == cases[1:]


def test_only_the_case_that_failed_its_visit_goes_back_to_reinspection(api_client):
    from app.db import pool
    from app.modules.complaints.queries import return_to_reinspection

    _, failed = (add_row("complaints", complaint_number=f"C-{n}") for n in range(2))
    with pool.connection() as conn:
        return_to_reinspection(conn, failed)
    assert [stage == "reinspection" for stage in column("complaints", "enforcement_stage")] == [False, True]


def test_only_open_cases_are_counted_at_an_address(api_client):
    from app.db import pool
    from app.modules.complaints.queries import open_cases_by_address

    for number, status in enumerate(("investigating", "resolved", "dismissed")):
        add_row("complaints", complaint_number=f"C-{number}", status=status, subject_property_address="1 Main St")
    with pool.connection() as conn:
        assert open_cases_by_address(conn) == {"1 main st": 1}
