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


from tests.support.payments import make_registration, ok, sql


def delete(client, reg):
    return client.delete(f"/api/calendar/programs/registrations/{reg['id']}")


def test_a_paid_registration_is_kept(admin_client, anon_client):
    reg = make_registration(admin_client, anon_client, payment_status="paid")
    assert delete(admin_client, reg).status_code == 409
    assert sql("SELECT status FROM program_registrations WHERE id = %s", reg["id"]) == ("confirmed",)


def test_a_freed_place_goes_to_the_first_in_line(admin_client, anon_client):
    reg = make_registration(admin_client, anon_client)
    program = sql("UPDATE recreation_programs SET capacity = 1 WHERE id = (SELECT program_id FROM program_registrations WHERE id = %s) RETURNING id",
                  reg["id"])[0]
    waiting = [
        ok(anon_client.post(f"/api/calendar/programs/{program}/register", json={"participant_name": name, "contact_phone": "555-0100"}), 201)
        for name in ("First", "Second")
    ]
    assert [w["status"] for w in waiting] == ["waitlisted"] * 2
    ok(delete(admin_client, reg))
    assert sql("SELECT array_agg(status ORDER BY id) FROM program_registrations WHERE program_id = %s", program) == (["confirmed", "waitlisted"],)
