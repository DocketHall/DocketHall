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


"""Changes staff make to facilities, programs and bookings are kept in the audit log."""

from tests.support.complaints import audits
from tests.support.payments import make_registration, make_reservation, ok


def test_facility_changes_are_recorded(admin_client):
    hall = ok(admin_client.post("/api/calendar/facilities", json={"name": "Hall"}), 201)["id"]
    ok(admin_client.patch(f"/api/calendar/facilities/{hall}", json={"name": "Old hall"}))
    ok(admin_client.delete(f"/api/calendar/facilities/{hall}"))
    assert audits("calendar.facility") == [
        ("admin", f"calendar.facility_{what}", "facility", str(hall)) for what in ("create", "update", "delete")]


def test_reservation_changes_are_recorded(admin_client):
    number = make_reservation()["id"]
    ok(admin_client.patch(f"/api/calendar/reservations/{number}", json={"status": "declined"}))
    ok(admin_client.delete(f"/api/calendar/reservations/{number}"))
    assert audits("calendar.reservation") == [
        ("admin", f"calendar.reservation_{what}", "reservation", str(number)) for what in ("update", "delete")]


def test_program_changes_are_recorded(admin_client):
    program = ok(admin_client.post("/api/calendar/programs", json={"title": "Camp", "start_date": "2099-06-01"}), 201)["id"]
    ok(admin_client.patch(f"/api/calendar/programs/{program}", json={"title": "Day camp"}))
    ok(admin_client.delete(f"/api/calendar/programs/{program}"))
    assert audits("calendar.program_") == [
        ("admin", f"calendar.program_{what}", "recreation_programs", str(program)) for what in ("create", "update", "delete")]


def test_registration_changes_are_recorded(admin_client, anon_client):
    number = make_registration(admin_client, anon_client)["id"]
    ok(admin_client.patch(f"/api/calendar/programs/registrations/{number}", json={"staff_notes": "Called"}))
    ok(admin_client.delete(f"/api/calendar/programs/registrations/{number}"))
    assert audits("calendar.registration") == [
        ("admin", f"calendar.registration_{what}", "program_registrations", str(number)) for what in ("update", "delete")]
