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
"""Properties that are inspected again and again: the next day, who is reminded, the certificate, and who may do what."""

import pytest

from tests.support.clock import set_clock
from tests.support.payments import clerk, ok, sql
from tests.support.permits import catch_mail, pdf_text

URL = "/api/permits/compliance-programs"


def program(admin, **over):
    return ok(admin.post(URL, json={"property_address": "12 Elm St", **over}), 201)


def inspect(admin, made, result, day="2028-01-31", **over):
    return ok(admin.post(f"{URL}/{made['id']}/record-inspection", json={"result": result, "inspected_date": day, **over}))


@pytest.mark.parametrize(("months", "day", "next_day"), [
    (12, "2028-02-29", "2029-02-28"), (1, "2028-01-31", "2028-02-29"), (24, "2028-12-31", "2030-12-31"), (3, "2028-11-30", "2029-02-28")])
def test_the_next_inspection_is_a_full_cycle_after_one_that_passed(admin_client, months, day, next_day):
    done = inspect(admin_client, program(admin_client, cycle_months=months), "passed", day)
    assert (done["last_inspected_date"], done["next_inspection_date"], done["status"]) == (day, next_day, "active")


def test_the_certificate_number_comes_with_the_first_pass_and_stays(admin_client):
    made = program(admin_client)
    failed = inspect(admin_client, made, "failed")
    assert (failed["status"], failed["next_inspection_date"], failed["certificate_number"]) == ("non_compliant", "2028-03-01", "")
    held = inspect(admin_client, made, "conditional", "2028-03-01")
    assert (held["status"], held["next_inspection_date"], held["certificate_number"]) == ("non_compliant", "2028-03-31", "")
    number = f"CMP-2028-{made['id']:04d}"
    passed = inspect(admin_client, made, "passed", "2028-03-31", notes="Fixed")
    assert (passed["status"], passed["certificate_number"], passed["notes"]) == ("active", number, "Fixed")
    again = inspect(admin_client, made, "passed", "2029-03-31")
    assert (again["certificate_number"], again["notes"]) == (number, "Fixed")


def test_an_inspection_without_a_day_was_today_in_the_city(admin_client, monkeypatch):
    set_clock(monkeypatch, "2028-06-02T04:30:00+00:00")
    assert inspect(admin_client, program(admin_client), "passed", "")["last_inspected_date"] == "2028-06-01"


@pytest.mark.parametrize(("next_day", "due"), [
    ("2028-05-31", "overdue"), ("2028-06-01", "due_soon"), ("2028-07-01", "due_soon"), ("2028-07-02", "ok"), ("", "unscheduled")])
def test_an_inspection_is_due_30_days_ahead_and_late_after_its_day(admin_client, monkeypatch, next_day, due):
    made = program(admin_client, next_inspection_date=next_day, local_agent_email="agent@example.com")
    set_clock(monkeypatch, "2028-06-02T04:59:59+00:00")  # still June 1 in the city
    listed, = ok(admin_client.get(URL))
    assert (listed["id"], listed["due_status"]) == (made["id"], due)
    mail = catch_mail(monkeypatch)
    assert ok(admin_client.post(f"{URL}/send-reminders"))["sent_count"] == len(mail) == (due in ("overdue", "due_soon"))
    assert all("12 Elm St" in body and next_day in body for _, _, body in mail)


def test_the_certificate_says_what_was_inspected(admin_client):
    made = program(admin_client, program_type="Fire Safety", parcel_id="PAR-7", unit_count=4, owner_name="Olive Owner",
                   local_agent_name="Al Agent", local_agent_phone="555-010-0100")
    inspect(admin_client, made, "passed", inspector="Ida Inspector")
    text = pdf_text(admin_client.get(f"{URL}/{made['id']}/certificate").content)
    for part in ("CertificateofCompliance—FIRESAFETY", f"CMP-2028-{made['id']:04d}", "12ElmSt", "PAR-7/4unit(s)", "OliveOwner",
                 "AlAgent(555-010-0100)", "January31,2028(Passed)", "IdaInspector", "January31,2029", "StatusActive"):
        assert part in text, part


def test_only_permit_staff_manage_programs(admin_client, applicant_client, anon_client):
    made = program(admin_client)
    one = f"{URL}/{made['id']}"
    calls = [("GET", URL, None), ("POST", URL, {"property_address": "X"}), ("PATCH", one, {"status": "exempt"}), ("DELETE", one, None),
             ("POST", f"{one}/record-inspection", {"result": "passed"}), ("GET", f"{one}/certificate", None), ("POST", f"{URL}/send-reminders", None)]
    for client, answer in {anon_client: 401, applicant_client: 403, clerk("licensing.manage"): 403}.items():
        for method, path, body in calls:
            assert client.request(method, path, json=body).status_code == answer, (method, path)
    assert sql("SELECT status, last_result, (SELECT count(*) FROM recurring_compliance_programs) FROM recurring_compliance_programs") == ("active", "pending", 1)
    assert inspect(clerk("permits.manage"), made, "passed")["last_result"] == "passed"
