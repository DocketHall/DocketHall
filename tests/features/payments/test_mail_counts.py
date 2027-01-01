"""What is said about billing and permit mail matches what was really queued, also while outgoing email is off."""

import pytest

from tests.support.outbox import mail_settings
from tests.support.payments import make_bill, ok, sql, upload
from tests.support.permits import catch_mail
from tests.support.questions import agree, question as asked

BILLS = "/api/payments/bills"
AUTOMATIC = "/api/payments/automation-settings"
STATUS = "/api/notifications/mail-status"
RULE = {"auto_late_fees_enabled": True, "grace_days": 0, "flat_fee": "$15.00"}


def overdue(admin):
    return make_bill(admin, bill_type="citation", due_date="2020-01-01", payer_email="pat@example.com")


def reminded_on(bill):
    return sql("SELECT last_notice_on FROM municipal_bills WHERE id = %s", bill["id"])[0]


def test_a_screen_can_ask_whether_mail_is_set_up(admin_client, anon_client):
    assert ok(admin_client.get(STATUS)) == {"configured": False, "has_site_address": True}
    mail_settings()
    assert ok(admin_client.get(STATUS)) == {"configured": True, "has_site_address": True}
    assert anon_client.get(STATUS).status_code == 401


def test_imported_bills_count_no_email_while_mail_is_off(admin_client):
    row = "reference_number,bill_type,payer_name,payer_email,amount_due\nC-1,citation,Pat,pat@example.com,10"
    done = ok(upload(admin_client, f"{BILLS}/import-csv", row, send_emails="true"))
    assert (done["created"], done["emailed"]) == (1, 0)


def test_late_fees_count_no_email_while_mail_is_off(admin_client):
    overdue(admin_client)
    body = {"bill_type": "citation", "flat_fee": "5", "send_emails": True}
    assert "Nobody will be emailed." in asked(admin_client.post(f"{BILLS}/apply-late-fees", json=body))["because"]
    assert ok(agree(admin_client, "POST", f"{BILLS}/apply-late-fees", json=body)) == {"applied": 1, "emailed": 0, "left_out": ""}


def test_a_reminder_that_was_not_queued_is_not_recorded(admin_client):
    from app.payments import late_fees

    bill = overdue(admin_client)
    ok(agree(admin_client, "PUT", AUTOMATIC, json=RULE))
    done = late_fees.run_daily_late_fees_and_delinquency()
    assert (done["late_fee_emails"], done["delinquency_notices"], reminded_on(bill)) == (0, 0, None)
    mail_settings()
    assert late_fees.run_daily_late_fees_and_delinquency()["delinquency_notices"] == 1
    assert reminded_on(bill)


@pytest.mark.parametrize("path", ["contractors", "compliance-programs"])
def test_permit_reminders_count_only_queued_messages(admin_client, path):
    sql("INSERT INTO contractor_licenses (license_number, business_name, email, license_expires_at) "
        "VALUES ('L-1', 'Fence Co', 'fence@example.com', CURRENT_DATE - 1)")
    sql("INSERT INTO recurring_compliance_programs (program_type, property_address, local_agent_email, next_inspection_date, status) "
        "VALUES ('Fire Safety', '12 Elm St', 'agent@example.com', '2020-01-01', 'active')")
    url = f"/api/permits/{path}/send-reminders"
    off = ok(admin_client.post(url))
    assert (off["sent_count"], off["unsent_count"], off["recipients"]) == (0, 1, [])
    mail_settings()
    on = ok(agree(admin_client, "POST", url))
    assert (on["sent_count"], on["unsent_count"]) == (1, 0)


def test_renewal_notices_count_only_queued_messages(admin_client):
    sql("INSERT INTO contractor_licenses (license_number, business_name, email, license_expires_at) "
        "VALUES ('L-1', 'Fence Co', 'fence@example.com', CURRENT_DATE + 5)")
    done = ok(agree(admin_client, "POST", "/api/permits/renewals/generate", json={}))
    assert (done["created_bills"], done["emailed"]) == (1, 0)


def test_the_daily_digest_is_not_sent_without_recipients(admin_client):
    mail_settings()
    sql("INSERT INTO contractor_licenses (license_number, business_name, license_expires_at) VALUES ('L-1', 'Fence Co', CURRENT_DATE - 1)")
    done = ok(agree(admin_client, "POST", "/api/permits/reports/send-daily-digest"))
    assert (done["sent"], done["items"]) == (False, 1)


def test_code_cases_that_cannot_be_counted_are_unavailable_not_zero(admin_client, monkeypatch):
    from app.modules.permits.parcels import views as parcel_views
    from app.modules.permits.reports import operational as operational_report
    from app.registry.offers import CodeCases

    def broken(conn, *_):
        conn.execute("SELECT no_such_column")

    offer = CodeCases(at_address=broken, totals=broken, open_by_address=broken)
    for module in (operational_report, parcel_views):
        monkeypatch.setattr(module, "find_offer", lambda _kind: offer)
    mail = catch_mail(monkeypatch)
    ok(admin_client.post("/api/permits/parcels", json={"parcel_id": "P-1", "address": "12 Elm St"}), 201)
    parcel, = ok(admin_client.get("/api/permits/parcels/map"))
    assert parcel["open_code_cases"] is None
    assert ok(admin_client.get("/api/permits/reports/summary"))["code_enforcement"] == {"total": None, "open": None, "overdue": None}
    report = admin_client.get("/api/permits/reports/summary.csv").text
    assert "Code Enforcement,Open Cases,Unavailable" in report and "Code Enforcement,Overdue Deadlines,Unavailable" in report
    ok(agree(admin_client, "POST", "/api/permits/reports/send-daily-digest"))
    assert any("Code Enforcement Deadlines: unavailable" in body for _, _, body in mail)
