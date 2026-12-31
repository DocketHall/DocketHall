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

"""Programs."""

from __future__ import annotations

import csv
import io
import uuid

import pytest

from tests.support.complaints import audits
from tests.support.payments import make_reservation, ok, sql
from tests.support.questions import agree

URL = "/api/calendar/programs"


def test_program_registration_capacity_waitlist_and_auto_promote(admin_client, applicant_client, anon_client):
    assert anon_client.get("/api/calendar/programs").status_code == 401
    assert applicant_client.get("/api/calendar/programs").status_code == 403

    prog = admin_client.post(
        "/api/calendar/programs",
        json={
            "title": "Youth Soccer Clinic",
            "category": "Youth Sports",
            "age_group": "Ages 6-10",
            "location": "North Park",
            "schedule_summary": "Sat 9:00 AM - 11:00 AM",
            "start_date": "2026-12-20",
            "capacity": 1,
            "fee_amount": "$25.00",
            "is_public": True,
            "status": "open",
        },
    )
    assert prog.status_code == 201, prog.text
    prog_id = prog.json()["id"]
    assert prog.json()["spots_remaining"] == 1

    pub_list = anon_client.get("/api/calendar/programs/public")
    assert pub_list.status_code == 200
    assert any(p["id"] == prog_id and p["spots_remaining"] == 1 for p in pub_list.json())

    # First registrant gets confirmed
    r1 = anon_client.post(
        f"/api/calendar/programs/{prog_id}/register",
        json={
            "participant_name": "Alex Rivera",
            "participant_age": "8",
            "guardian_name": "Maria Rivera",
            "contact_email": "maria@example.com",
        },
    )
    assert r1.status_code == 201, r1.text
    reg1 = r1.json()
    assert reg1["status"] == "confirmed"
    assert reg1["payment_status"] == "unpaid"
    assert reg1["registration_number"].startswith("REG-")

    # Second registrant gets waitlisted automatically
    r2 = anon_client.post(
        f"/api/calendar/programs/{prog_id}/register",
        json={
            "participant_name": "Sam Lee",
            "participant_age": "9",
            "guardian_name": "Chris Lee",
            "contact_email": "chris@example.com",
        },
    )
    assert r2.status_code == 201, r2.text
    reg2 = r2.json()
    assert reg2["status"] == "waitlisted"

    # Public lookup works
    lk = anon_client.get(f"/api/calendar/programs/registrations/public-lookup?registration_number={reg2['registration_number']}")
    assert lk.status_code == 200, lk.text
    assert lk.json()["status"] == "waitlisted"

    # Cancelling reg1 auto-promotes reg2 to confirmed
    cancel = admin_client.patch(
        f"/api/calendar/programs/registrations/{reg1['id']}",
        json={"status": "cancelled"},
    )
    assert cancel.status_code == 200, cancel.text
    assert cancel.json().get("promoted_registration_number") == reg2["registration_number"]

    lk_after = anon_client.get(f"/api/calendar/programs/registrations/public-lookup?registration_number={reg2['registration_number']}")
    assert lk_after.status_code == 200
    assert lk_after.json()["status"] == "confirmed"

    # Roster CSV export
    csv_res = admin_client.get(f"/api/calendar/programs/{prog_id}/registrations/export")
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers["content-type"]
    assert "Alex Rivera" in csv_res.text and "Sam Lee" in csv_res.text


def test_public_program_lookup_strips_pii_and_respects_toggle(admin_client, anon_client):
    prog = admin_client.post(
        "/api/calendar/programs",
        json={
            "title": f"Youth Soccer {uuid.uuid4().hex[:6]}",
            "category": "Sports",
            "start_date": "2026-06-01",
            "capacity": 10,
            "fee_amount": "$25.00",
        },
    )
    assert prog.status_code == 201, prog.text
    pid = prog.json()["id"]

    reg = anon_client.post(
        f"/api/calendar/programs/{pid}/register",
        json={
            "participant_name": "Secret Kid",
            "guardian_name": "Secret Guardian",
            "contact_email": "secret-parent@example.com",
            "contact_phone": "555-0199",
            "notes": "Private allergy note",
        },
    )
    assert reg.status_code == 201, reg.text
    reg_num = reg.json()["registration_number"]

    lk = anon_client.get(f"/api/calendar/programs/registrations/public-lookup?registration_number={reg_num}")
    assert lk.status_code == 200, lk.text
    data = lk.json()
    for pii_key in ("participant_name", "guardian_name", "contact_email", "contact_phone", "notes", "staff_notes"):
        assert pii_key not in data


def _staff_program(admin, **over):
    return ok(admin.post(URL, json={"title": "Swim Lessons", "start_date": "2099-06-01", **over}), 201)


def _join(client, program_id, name="Sam", **over):
    return ok(client.post(f"{URL}/{program_id}/register", json={
        "participant_name": name, "contact_phone": "555-0100", **over}), 201)


def _refused(res, status, detail):
    assert (res.status_code, res.json()["detail"]) == (status, detail)


@pytest.mark.parametrize(("path", "words"), [
    ("facilities", None), ("programs", "Cannot delete a program with paid registrations; cancel or close it instead")])
def test_what_someone_paid_for_is_not_deleted(admin_client, anon_client, path, words):
    if path == "programs":
        parent = _staff_program(admin_client)["id"]
        sql("UPDATE program_registrations SET payment_status = 'paid' WHERE id = %s", _join(anon_client, parent)["id"])
    else:
        parent = sql("SELECT facility_id FROM facility_reservations WHERE id = %s", make_reservation(payment_status="paid")["id"])[0]
    res = admin_client.delete(f"/api/calendar/{path}/{parent}")
    assert res.status_code == 409
    assert words in (None, res.json()["detail"])
    table = {"programs": "recreation_programs", "facilities": "reservable_facilities"}[path]
    assert sql(f"SELECT count(*) FROM {table} WHERE id = %s", parent) == (1,)


def test_deleting_a_program_removes_its_unpaid_registrations(admin_client, anon_client):
    program = _staff_program(admin_client)["id"]
    _join(anon_client, program)
    assert ok(agree(admin_client, "DELETE", f"{URL}/{program}")) == {"deleted": True, "id": program}
    assert sql("SELECT count(*) FROM program_registrations") == (0,)
    _refused(admin_client.delete(f"{URL}/{program}"), 404, "Program not found")


def test_a_malformed_email_is_refused(admin_client, anon_client):
    program = _staff_program(admin_client)["id"]
    assert anon_client.post(f"{URL}/{program}/register", json={
        "participant_name": "Alex", "contact_email": "bad\n@example.com"}).status_code == 422
    _join(anon_client, program, "Alex", contact_email="alex@example.com")


def test_a_new_program_is_tidied_and_given_defaults(admin_client):
    made = _staff_program(admin_client, title=" Swim ", category=" ", fee_amount=" ", location=" Pool ", end_date="2099-07-01")
    assert {k: made[k] for k in made if k not in ("id", "created_at", "updated_at")} == {
        "title": "Swim", "category": "Recreation", "description": "", "instructor": "", "location": "Pool", "age_group": "",
        "schedule_summary": "", "start_date": "2099-06-01", "end_date": "2099-07-01", "registration_deadline": "", "capacity": 20,
        "fee_amount": "$0.00", "fee_note": "", "fee_text": "Free", "fee_how": "", "is_public": True, "status": "open", "enrolled_count": 0, "waitlist_count": 0,
        "spots_remaining": 20, "is_full": False}


def field(name):
    """The refusal of a date, beside its field."""
    return [{"loc": ["body", name], "msg": "Enter the date as YYYY-MM-DD", "type": "value_error"}]


@pytest.mark.parametrize(("over", "detail"), [
    ({"start_date": " ", "end_date": "soon"}, "Start date is required"),
    ({"start_date": "June"}, field("start_date")),
    ({"end_date": "June", "registration_deadline": "May"}, field("end_date")),
    ({"registration_deadline": "May", "fee_amount": "Call us"}, field("registration_deadline")),
])
def test_a_program_needs_clear_dates(admin_client, over, detail):
    _refused(admin_client.post(URL, json={"title": "Swim", "start_date": "2099-06-01", **over}), 400, detail)


def test_changing_a_program_keeps_what_was_not_sent(admin_client):
    made = _staff_program(admin_client, location="Pool", capacity=5, fee_amount="$5.00", registration_deadline="2099-05-01")
    kept = ok(admin_client.patch(f"{URL}/{made['id']}", json={"title": " Swim II ", "start_date": "", "location": None}))
    assert kept.pop("updated_at") > made.pop("updated_at")
    assert kept == {**made, "title": "Swim II"}
    changed = ok(admin_client.patch(f"{URL}/{made['id']}", json={
        "location": " ", "is_public": False, "status": "closed", "capacity": 0, "start_date": "2099-06-02", "fee_amount": " $6.00 "}))
    assert [changed[k] for k in ("location", "is_public", "status", "capacity", "spots_remaining", "start_date", "fee_amount")] == [
        "", False, "closed", 0, None, "2099-06-02", "$6.00"]


def test_a_change_to_a_program_is_checked(admin_client):
    program = _staff_program(admin_client)["id"]
    _refused(admin_client.patch(f"{URL}/{program}", json={"start_date": "June"}), 400, field("start_date"))
    _refused(admin_client.patch(f"{URL}/999999", json={"title": "New"}), 404, "Program not found")


def test_the_public_list_leaves_out_cancelled_and_private_programs(admin_client, anon_client):
    later = _staff_program(admin_client, title="Later", start_date="2099-08-01", category="Arts")["id"]
    sooner = _staff_program(admin_client, title="Sooner", status="closed")["id"]
    _staff_program(admin_client, status="cancelled")
    _staff_program(admin_client, is_public=False)
    assert [p["id"] for p in ok(anon_client.get(f"{URL}/public"))] == [sooner, later]
    assert [p["id"] for p in ok(anon_client.get(f"{URL}/public", params={"category": " Arts "}))] == [later]


def test_staff_lists_are_paged(admin_client, anon_client):
    first, last = (_staff_program(admin_client, start_date=day)["id"] for day in ("2099-06-01", "2099-07-01"))
    page = admin_client.get(URL, params={"limit": 1})
    assert ([p["id"] for p in ok(page)], page.headers["X-Next-Offset"]) == ([last], "1")
    assert [p["id"] for p in ok(admin_client.get(URL, params={"limit": 1, "offset": 1}))] == [first]

    for name in ("Ann", "Bo", "Cy"):
        _join(anon_client, first, name)
    sql("UPDATE program_registrations SET status = 'waitlisted' WHERE participant_name = 'Ann'")
    roster = f"{URL}/{first}/registrations"
    page = admin_client.get(roster, params={"limit": 2})
    assert ([r["participant_name"] for r in ok(page)], page.headers["X-Has-More"]) == (["Bo", "Cy"], "true")
    (ann,) = ok(admin_client.get(roster, params={"limit": 2, "offset": 2}))
    assert [ann[k] for k in ("participant_name", "program_title", "start_date", "hold_expires_at")] == ["Ann", "Swim Lessons", "2099-06-01", None]
    _refused(admin_client.get(f"{URL}/999999/registrations"), 404, "Program not found")


def test_an_unknown_registration_number_is_not_found(anon_client):
    _refused(anon_client.get(f"{URL}/registrations/public-lookup", params={"registration_number": "REG-0"}), 404, "Registration not found")


def test_program_roster_export_audits_and_sets_nosniff(admin_client, anon_client):
    program = _staff_program(admin_client, title="Swim: Level 1")["id"]
    made = _join(anon_client, program, "Child", participant_age="8", guardian_name="=Parent")
    resp = admin_client.get(f"{URL}/{program}/registrations/export")
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers["cache-control"] == "private, no-store"
    assert resp.headers["content-disposition"] == 'attachment; filename="Swim_Level_1_roster.csv"'
    heading, line = csv.reader(io.StringIO(resp.content.decode("utf-8-sig")))
    assert heading == ["Registration #", "Participant", "Age", "Guardian", "Email", "Phone",
                       "Emergency Contact", "Status", "Fee", "Payment Status", "Notes", "Registered At"]
    assert line[:11] == [made["registration_number"], "Child", "8", "'=Parent", "", "555-0100", "", "Confirmed", "Free", "Waived", ""]
    assert audits("calendar.program_roster") == [
        ("admin", "calendar.program_roster_export", "recreation_programs", str(program))]
    _refused(admin_client.get(f"{URL}/999999/registrations/export"), 404, "Program not found")
