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
"""Bills for licenses, registrations and inspections that are up for renewal."""

"""What a compliance program accepts, and that a change or an override touches only that program."""

import pytest

from tests.support.payments import ok, sql

URL = "/api/permits/compliance-programs"


def add(admin, **over):
    return ok(admin.post(URL, json={"property_address": "1 Elm St", **over}), 201)


def listed(admin):
    return {p["id"]: p for p in ok(admin.get(URL))}


@pytest.mark.parametrize(("over", "detail"), [
    ({"property_address": "   "}, "Property address is required"),
    ({"status": "paused"}, "Invalid status"),
    ({"last_result": "great"}, "Invalid inspection result"),
])
def test_a_program_with_a_missing_address_or_unknown_word_is_refused(admin_client, over, detail):
    res = admin_client.post(URL, json={"property_address": "1 Elm St", **over})
    assert (res.status_code, res.json()["detail"]) == (400, detail)
    assert listed(admin_client) == {}


@pytest.mark.parametrize(("change", "detail"), [
    ({"status": "paused"}, "Invalid status"),
    ({"last_result": "great"}, "Invalid inspection result"),
])
def test_an_edit_with_an_unknown_word_is_refused(admin_client, change, detail):
    program = add(admin_client)["id"]
    res = admin_client.patch(f"{URL}/{program}", json=change)
    assert (res.status_code, res.json()["detail"]) == (400, detail)


def test_an_edit_takes_known_words_in_any_letter_case(admin_client):
    program = add(admin_client)["id"]
    saved = ok(admin_client.patch(f"{URL}/{program}", json={"status": "Suspended", "last_result": "Failed"}))
    assert (saved["status"], saved["last_result"]) == ("suspended", "failed")


def test_an_edit_changes_one_program_and_keeps_the_dates_it_does_not_send(admin_client):
    dates = {"last_inspected_date": "2018-01-01", "next_inspection_date": "2099-01-01"}
    edited = add(admin_client, **dates)["id"]
    other = add(admin_client, **dates, notes="Other")["id"]

    def saved(program):
        p = listed(admin_client)[program]
        return p["last_inspected_date"], p["next_inspection_date"], p["notes"]

    ok(admin_client.patch(f"{URL}/{edited}", json={"notes": "Called"}))
    assert saved(edited) == ("2018-01-01", "2099-01-01", "Called")
    ok(admin_client.patch(f"{URL}/{edited}", json={"last_inspected_date": "2017-01-01", "next_inspection_date": "2017-02-02"}))
    assert saved(edited) == ("2017-01-01", "2017-02-02", "Called")
    assert saved(other) == ("2018-01-01", "2099-01-01", "Other")


def test_leave_to_print_a_certificate_covers_one_program(admin_client):
    allowed = add(admin_client, last_result="failed")["id"]
    other = add(admin_client, last_result="failed")["id"]
    ok(admin_client.post(f"{URL}/{allowed}/certificate", json={"reason": "Repairs are booked"}))
    assert admin_client.get(f"{URL}/{other}/certificate").status_code == 400
    assert sql("SELECT certificate_number, certificate_override_at FROM recurring_compliance_programs WHERE id = %s",
               other) == ("", None)
