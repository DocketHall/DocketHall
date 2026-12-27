"""Who downloaded a list of people is in the audit log, whichever list it was."""

import pytest

from tests.support.integrations import audits
from tests.support.payments import make_permit, make_registration, ok, sql
from tests.support.questions import agree


@pytest.mark.parametrize(("url", "action", "about"), [
    ("/api/permits/export.csv", "permits.export", "Exported 1 permit(s)"),
    ("/api/permits/reports/assessor.csv?status=all_statuses", "permits.report_export", "the permit log as CSV (0 permit(s))"),
    ("/api/permits/reports/assessor.pdf", "permits.report_export", "the permit log as PDF (0 permit(s))"),
    ("/api/permits/reports/inspector.csv", "permits.report_export", "the inspection summary as CSV (1 permit(s))"),
    ("/api/permits/reports/inspector.pdf", "permits.report_export", "the inspection summary as PDF (1 permit(s))"),
    ("/api/permits/reports/doli.csv?year=2031", "permits.report_export", "as CSV (0 permit(s))"),
    ("/api/permits/reports/doli.pdf?year=2031", "permits.report_export", "as PDF (0 permit(s))"),
    ("/api/payments/reconciliation.csv", "payments.reconciliation_export", "reconciliation row(s) as CSV"),
    ("/api/utilities/tax-certification.csv?year=2031", "utilities.tax_roll_export", "the 2031 delinquent utility roll as CSV (0 account(s))"),
    ("/api/records/requests/export.csv", "records.foia_export", "Exported 1 records request(s)"),
])
def test_a_download_is_logged_with_who_and_how_much(admin_client, url, action, about):
    make_permit(admin_client, admin_client)
    sql("UPDATE permits SET status = 'submitted'")
    sql("INSERT INTO public_records_requests (request_number, requester_name, subject) VALUES ('PRR-1', 'José', 'Minutes')")
    if "all_statuses" in url:
        about = about.replace("(0", "(1")
    res = admin_client.get(url)
    assert res.status_code == 200, res.text
    ((who, logged, _, _),) = audits(action)
    assert (who, logged) == ("admin", action)
    assert about in sql("SELECT summary FROM core_audit_log WHERE action = %s", action)[0]
    if ".csv" in url:
        # Without the mark, Excel shows the wrong letters for an accent.
        assert res.content.startswith(b"\xef\xbb\xbf")
        assert res.headers["cache-control"] == "private, no-store"
        assert "x-file-note" not in res.headers


def test_a_programs_roster_and_the_answers_to_a_posting_are_logged_too(admin_client, anon_client):
    make_registration(admin_client, anon_client)
    program = sql("SELECT id FROM recreation_programs")[0]
    ok_csv = admin_client.get(f"/api/calendar/programs/{program}/registrations/export")
    assert ok_csv.status_code == 200
    assert audits("calendar.program_roster_export") == [("admin", "calendar.program_roster_export", "recreation_programs", str(program))]
    notice = ok(agree(admin_client, "POST", "/api/notices", json={"title": "Road work", "category": "bid", "body": "Plans"}), 201)["id"]
    sql("INSERT INTO city_notice_responses (notice_id, response_type, applicant_name) VALUES (%s, 'bid_planholder', '=1+1')", notice)
    res = admin_client.get(f"/api/notices/{notice}/responses.csv")
    assert "'=1+1" in res.text and "Number,Name,Email" in res.text
    assert audits("notice.responses_export") == [("admin", "notice.responses_export", "city_notices", str(notice))]


def test_an_export_of_answers_holds_those_of_one_form(admin_client, anon_client):
    forms = [ok(admin_client.post("/api/forms", json={"title": title, "fields": [{"key": "note", "label": "Note"}]}), 201)["id"]
             for title in ("Dogs", "Trees")]
    for form, note in zip(forms, ("Barking", "Fallen"), strict=True):
        ok(anon_client.post(f"/api/forms/public/{form}/submit", json={"responses": {"note": note}}), 201)
    said = admin_client.get(f"/api/forms/{forms[0]}/submissions.csv").text
    assert "Barking" in said and "Fallen" not in said


@pytest.mark.parametrize("url", ["/api/records/requests/export.csv", "/api/notices/1/responses.csv"])
def test_the_new_exports_are_for_those_who_handle_them(applicant_client, anon_client, url):
    assert applicant_client.get(url).status_code == 403
    assert anon_client.get(url).status_code == 401
