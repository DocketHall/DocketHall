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


"""Permit staff see code enforcement cases only if they may work on them and the module is on."""

import csv
import io

import pytest

from tests.support.modules import leave_out, switch_off
from tests.support.payments import ok, sql, uid
from tests.support.permits import catch_mail, sign_up
from tests.support.questions import agree


@pytest.mark.parametrize(("take_away", "permissions", "sees_it"), [
    (None, ["complaints.manage"], True), (None, [], False),
    (switch_off, ["complaints.manage"], False), (leave_out, ["complaints.manage"], False),
])
def test_code_cases_in_permit_screens(admin_client, api_app, monkeypatch, take_away, permissions, sees_it):
    address = f"{uid()} Main St"
    ok(admin_client.post("/api/permits/parcels", json={"parcel_id": f"P-{uid()}", "address": address}), 201)
    sql("INSERT INTO complaints (complaint_number, subject_property_address, status, reinspection_date) VALUES (%s, %s, 'submitted', '2020-01-01')",
        f"C-{uid()}", address)
    mail = catch_mail(monkeypatch)
    staff = sign_up(api_app, "non_admin_staff", "permits.manage", *permissions)
    if take_away:
        take_away(monkeypatch, "complaints")

    def get(path, **params):
        return staff.get(f"/api/permits/{path}", params=params)

    parcel, = [p for p in ok(get("parcels/map")) if p["address"] == address]
    rows = list(csv.reader(io.StringIO(get("reports/summary.csv").text)))
    ok(agree(staff, "POST", "/api/permits/reports/send-daily-digest"))
    assert {
        "profile": len(ok(get("parcels/profile", address=address))["code_enforcement"]),
        "map": parcel["open_code_cases"],
        "summary": ok(get("reports/summary"))["code_enforcement"]["open"],
        "csv": sum(int(r[2]) for r in rows if r and r[0] == "Code Enforcement" and "Open" in r[1]),
        "digest": len({body for _, _, body in mail if "Code Enforcement" in body}),
    } == dict.fromkeys(("profile", "map", "summary", "csv", "digest"), int(sees_it))
