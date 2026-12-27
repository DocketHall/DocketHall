"""Papers that reach people by mail say whom to ask for another format."""

from tests.support.payments import import_batch, ok, sql
from tests.support.pdf_samples import (
    bills,
    compliance_certificate_without_passing,
    office,
    permit_papers,
    violation_notices,
)
from tests.support.permits import pdf_text
from tests.support.questions import agree

# pdf_text leaves out spaces.
LINE = ("Togetthisinanotherformat,suchaslargeprint,contact"
        "JoLee,ADACoordinator:651-555-0101oraccess@oakridge.example.gov.")

MAILED = {
    "certificate_of_occupancy.pdf", "certificate_of_occupancy_without_passing.pdf", "hearing_letters.pdf",
    "compliance_certificate_without_passing.pdf", "violation_notice.pdf", "violation_notice_with_citation.pdf",
    "utility_statement_batch.pdf", "utility_bill_receipt.pdf",
}


def _papers(admin, applicant):
    return {
        **permit_papers(admin, applicant), **compliance_certificate_without_passing(admin),
        **violation_notices(admin), **bills(admin),
    }


def test_every_mailed_paper_ends_with_the_citys_accessibility_contact(admin_client, applicant_client):
    office(admin_client)
    found = _papers(admin_client, applicant_client)
    assert {name for name, pdf in found.items() if LINE in pdf_text(pdf)} == MAILED
    # Each neighbor's letter is mailed on its own.
    assert pdf_text(found["hearing_letters.pdf"]).count(LINE) == 2


def test_no_line_is_printed_while_the_city_has_no_phone_or_email(admin_client, applicant_client):
    found = _papers(admin_client, applicant_client)
    assert not [name for name, pdf in found.items() if "anotherformat" in pdf_text(pdf)]


def test_without_an_accessibility_contact_the_line_gives_city_halls_phone(admin_client, applicant_client):
    ok(admin_client.put("/api/branding", json={"office_phone": "651-555-0100"}))
    found = _papers(admin_client, applicant_client)
    line = "Togetthisinanotherformat,suchaslargeprint,contactCityHall:651-555-0100."
    assert {name for name, pdf in found.items() if line in pdf_text(pdf)} == MAILED


def test_statements_sent_to_the_mail_service_say_it_too(admin_client, monkeypatch):
    office(admin_client)
    import_batch(admin_client, rows=1)
    batch = sql("SELECT statement_meta->>'batch_id' FROM municipal_bills LIMIT 1")[0]
    sent = []
    monkeypatch.setattr(
        "app.modules.utilities.mailing._load_print_mail_runtime", lambda conn: (True, "custom", "key", {}))
    monkeypatch.setattr(
        "app.modules.utilities.mailing._send_letter_to_print_mail_api",
        lambda vendor, key, cfg, to, pdf, *_: sent.append(pdf) or "job-1")
    ok(agree(admin_client, "POST", f"/api/utilities/batches/{batch}/mail"))
    assert len(sent) == 1 and LINE in pdf_text(sent[0])
