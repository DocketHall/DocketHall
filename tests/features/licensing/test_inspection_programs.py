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
from app.values.dates import in_words

from tests.support.clock import set_clock
from tests.support.outbox import mail_settings
from tests.support.payments import clerk, ok, sql
from tests.support.permits import catch_mail, make_contractor, pdf_text
from tests.support.questions import agree

URL = "/api/permits/compliance-programs"


@pytest.fixture(autouse=True)
def after_the_inspections(monkeypatch):
    """A day after every inspection these tests record, as one cannot be dated ahead."""
    set_clock(monkeypatch, "2030-01-15T18:00:00+00:00")


def program(admin, **over):
    return ok(admin.post(URL, json={"property_address": "12 Elm St", **over}), 201)


def inspect(admin, made, result, day="2028-01-31", **over):
    if result == "failed":
        over = {"notes": "No smoke alarm", **over}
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
    number = f"COC-2028-{made['id']:04d}"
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
    assert ok(agree(admin_client, "POST", f"{URL}/send-reminders"))["sent_count"] == len(mail) == (due in ("overdue", "due_soon"))
    assert all("12 Elm St" in body and in_words(next_day) in body for _, _, body in mail)


def test_the_certificate_says_what_was_inspected(admin_client):
    made = program(admin_client, program_type="Fire Safety", parcel_id="PAR-7", unit_count=4, owner_name="Olive Owner",
                   local_agent_name="Al Agent", local_agent_phone="555-010-0100")
    inspect(admin_client, made, "passed", inspector="Ida Inspector")
    text = pdf_text(admin_client.get(f"{URL}/{made['id']}/certificate").content)
    for part in ("CertificateofCompliance—FIRESAFETY", f"COC-2028-{made['id']:04d}", "12ElmSt", "PAR-7/4units", "OliveOwner",
                 "AlAgent(555-010-0100)", "31Jan2028(Passed)", "IdaInspector", "31Jan2029", "StatusActive"):
        assert part in text, part


def test_only_licensing_staff_who_work_with_permits_manage_programs(admin_client, applicant_client, anon_client):
    made = program(admin_client)
    one = f"{URL}/{made['id']}"
    calls = [("GET", URL, None), ("POST", URL, {"property_address": "X"}), ("PATCH", one, {"status": "exempt"}), ("DELETE", one, None),
             ("POST", f"{one}/record-inspection", {"result": "passed"}), ("GET", f"{one}/certificate", None), ("POST", f"{URL}/send-reminders", None)]
    for client, answer in {anon_client: 401, applicant_client: 403, clerk("licensing.manage"): 403, clerk("permits.manage"): 403}.items():
        for method, path, body in calls:
            assert client.request(method, path, json=body).status_code == answer, (method, path)
    assert sql("SELECT status, last_result, (SELECT count(*) FROM recurring_compliance_programs) FROM recurring_compliance_programs") == ("active", "pending", 1)
    assert inspect(clerk("licensing.manage", "permits.manage"), made, "passed")["last_result"] == "passed"


@pytest.mark.parametrize("result", ["", "failed", "conditional"])
def test_a_property_that_has_not_passed_gets_a_certificate_only_from_an_administrator(admin_client, result):
    made = program(admin_client)
    if result:
        inspect(admin_client, made, result)
    url = f"{URL}/{made['id']}/certificate"
    manager = clerk("licensing.manage", "permits.manage")
    for client in (admin_client, manager):
        refused = client.get(url)
        assert refused.status_code == 400 and "must pass its inspection" in refused.text
    assert agree(manager, "POST", url, reason="Let me").status_code == 403
    assert admin_client.post(url).status_code == 409
    assert admin_client.get(url).status_code == 400
    ok(agree(admin_client, "POST", url, reason="Repairs agreed"))
    text = pdf_text(manager.get(url).content)
    assert "doesnothaveapassingresult" in text and "Repairsagreed" not in text
    assert "Repairs agreed" in sql("SELECT summary FROM core_audit_log WHERE action = 'permits.compliance_certificate_override'")[0]


def test_a_new_result_ends_the_administrators_decision(admin_client):
    made = program(admin_client)
    url = f"{URL}/{made['id']}/certificate"
    ok(agree(admin_client, "POST", url, reason="Repairs agreed"))
    ok(admin_client.patch(f"{URL}/{made['id']}", json={"notes": "Call first"}))
    assert admin_client.get(url).status_code == 200
    ok(admin_client.patch(f"{URL}/{made['id']}", json={"last_result": "failed"}))
    assert admin_client.get(url).status_code == 400
    ok(agree(admin_client, "POST", url, reason="Repairs agreed"))
    inspect(admin_client, made, "passed")
    assert "doesnothaveapassingresult" not in pdf_text(admin_client.get(url).content)
    assert agree(admin_client, "POST", url, reason="Again").status_code == 409
    inspect(admin_client, made, "failed")
    assert admin_client.get(url).status_code == 400


def test_a_property_that_failed_is_reminded_of_its_reinspection(admin_client, monkeypatch):
    made = program(admin_client, local_agent_email="agent@example.com")
    program(admin_client, status="suspended", next_inspection_date="2028-02-10", local_agent_email="other@example.com")
    inspect(admin_client, made, "failed")
    set_clock(monkeypatch, "2028-02-01T18:00:00+00:00")
    mail = catch_mail(monkeypatch)
    assert ok(agree(admin_client, "POST", f"{URL}/send-reminders"))["recipients"] == ["agent@example.com"]
    (_, subject, body), = mail
    assert "Reinspection Due" in subject and "reinspection for 12 Elm St is due soon" in body and "1 Mar 2028" in body


@pytest.mark.parametrize(("dates", "detail"), [
    ({"last_inspected_date": "2030-01-16"}, "The last inspection date cannot be in the future."),
    ({"last_inspected_date": "2029-06-01", "next_inspection_date": "2029-05-31"}, "The next inspection cannot be due before the last one."),
])
def test_impossible_dates_are_refused(admin_client, dates, detail):
    made = program(admin_client, last_inspected_date="2030-01-15", next_inspection_date="2030-01-15")
    for res in (admin_client.post(URL, json={"property_address": "9 Elm St", **dates}),
                admin_client.patch(f"{URL}/{made['id']}", json=dates)):
        assert res.status_code in (400, 422) and detail in res.text, res.text
    assert len(ok(admin_client.get(URL))) == 1
    res = admin_client.post(f"{URL}/{made['id']}/record-inspection", json={"result": "passed", "inspected_date": "2030-01-16"})
    assert res.status_code in (400, 422) and "cannot be in the future" in res.text, res.text


def test_dates_saved_before_they_were_checked_do_not_stop_another_change(admin_client):
    made = program(admin_client)
    sql("UPDATE recurring_compliance_programs SET last_inspected_date = '2031-01-01' WHERE id = %s", made["id"])
    assert ok(admin_client.patch(f"{URL}/{made['id']}", json={"notes": "Called"}))["notes"] == "Called"


@pytest.mark.parametrize(("status", "next_day", "due"), [
    ("non_compliant", "2030-01-14", "overdue"), ("non_compliant", "2030-01-15", "non_compliant"),
    ("suspended", "2030-01-14", "suspended")])
def test_a_late_reinspection_is_overdue(admin_client, status, next_day, due):
    program(admin_client, status=status, next_inspection_date=next_day)
    assert ok(admin_client.get(URL))[0]["due_status"] == due


@pytest.mark.parametrize(("status", "next_day", "says"), [
    ("active", "2030-01-14", "Thenextinspectionwasdue14Jan2030andisoverdue."),
    ("suspended", "2030-02-01", "programforthispropertyissuspended."),
    ("inactive", "2030-02-01", "programforthispropertyisinactive."),
    ("active", "2030-01-15", "")])
def test_the_certificate_and_its_check_page_say_what_no_longer_holds(
    admin_client, anon_client, monkeypatch, status, next_day, says
):
    made = program(admin_client, last_result="passed", status=status, next_inspection_date=next_day)
    text = pdf_text(admin_client.get(f"{URL}/{made['id']}/certificate").content)
    assert (says in text) if says else ("overdue" not in text and "programforthisproperty" not in text)
    code = sql("SELECT verify_code FROM recurring_compliance_programs WHERE id = %s", made["id"])[0]
    page = anon_client.get("/api/permits/public/verify", params={"code": code}).text
    assert "Last inspection: Passed (date not recorded)." in page
    assert ("is overdue" in page) == (next_day < "2030-01-15")


def test_an_older_inspection_does_not_replace_a_later_result(admin_client):
    made = program(admin_client)
    inspect(admin_client, made, "failed", "2029-06-02")
    res = admin_client.post(f"{URL}/{made['id']}/record-inspection", json={"result": "passed", "inspected_date": "2029-06-01"})
    assert res.status_code in (400, 422) and "An inspection on 2 Jun 2029 is already recorded" in res.text, res.text
    listed, = ok(admin_client.get(URL))
    assert (listed["status"], listed["last_result"], listed["last_inspected_date"]) == ("non_compliant", "failed", "2029-06-02")
    assert inspect(admin_client, made, "passed", "2029-06-02")["status"] == "active"


def test_a_failed_inspection_says_why_and_the_agent_is_told(admin_client, monkeypatch):
    made = program(admin_client, local_agent_email="agent@example.com", local_agent_name="Al Agent", program_type="Fire Safety")
    mail = catch_mail(monkeypatch)
    refused = admin_client.post(f"{URL}/{made['id']}/record-inspection", json={"result": "failed", "inspected_date": "2028-01-31", "notes": " "})
    assert refused.status_code == 400 and "what must be corrected" in refused.text and mail == []
    assert inspect(admin_client, made, "failed")["told"] == "agent@example.com was emailed."
    ((addresses, subject, body),) = mail
    assert addresses == ["agent@example.com"] and "Not Passed" in subject and body.startswith("Hello Al Agent,")
    for part in ("12 Elm St did not pass its Fire Safety inspection on 31 Jan 2028", "No smoke alarm", "due by 1 Mar 2028"):
        assert part in body, part
    assert "told" not in inspect(admin_client, made, "passed", "2028-02-20")
    assert len(mail) == 1


def test_staff_learn_that_a_failed_inspection_reached_nobody(admin_client):
    assert inspect(admin_client, program(admin_client), "failed")["told"] == "No email address was given or confirmed, so tell them yourself."


def test_a_certificate_number_from_before_is_kept(admin_client):
    made = program(admin_client)
    sql("UPDATE recurring_compliance_programs SET certificate_number = 'CMP-2025-0003' WHERE id = %s", made["id"])
    assert inspect(admin_client, made, "passed")["certificate_number"] == "CMP-2025-0003"


def test_staff_see_how_many_reminders_go_out_before_they_do(admin_client, monkeypatch):
    for day, email in (("2030-01-10", "a@example.com"), ("2030-02-14", "b@example.com"), ("2030-02-15", "c@example.com"),
                       ("2030-01-20", ""), ("", "d@example.com")):
        program(admin_client, next_inspection_date=day, local_agent_email=email)
    mail = catch_mail(monkeypatch)
    mail_settings()
    question = admin_client.post(f"{URL}/send-reminders").json()["question"]
    assert question["title"] == "Email a reminder to 2 local agents now?"
    assert question["because"] == ["Due as well, but without an email address: 1."] and mail == []
    ok(agree(admin_client, "POST", f"{URL}/send-reminders"))
    assert sorted(to for (to,), _, _ in mail) == ["a@example.com", "b@example.com"]


def test_staff_see_how_many_contractors_would_be_reminded(admin_client):
    for over in ({"email": "a@example.com", "license_expires_at": "2030-01-20"}, {"license_expires_at": "2030-01-20"},
                 {"email": "b@example.com", "license_expires_at": "2099-01-01"}, {"email": "c@example.com", "status": "revoked"}):
        make_contractor(admin_client, **over)
    mail_settings()
    question = admin_client.post("/api/permits/contractors/send-reminders").json()["question"]
    assert (question["title"], question["because"]) == (
        "Email a reminder to 1 contractor now?", ["Due as well, but without an email address: 1."]
    )


def test_nobody_is_asked_about_reminders_that_go_to_nobody(admin_client):
    make_contractor(admin_client, license_expires_at="2030-01-20")
    done = ok(admin_client.post("/api/permits/contractors/send-reminders"))
    assert (done["sent_count"], done["skipped_count"], done["unsent_count"]) == (0, 1, 0)
