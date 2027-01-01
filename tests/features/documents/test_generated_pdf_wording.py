"""Generated PDFs say what they are: titles, headings and stand-ins for missing descriptions."""

import io

import pytest
from pypdf import PdfReader

from app.pdf.check_report import is_placeholder_alt
from app.pdf.check_tags import analyze_structure
from app.pdf.ua import render_pdf_ua
from tests.support.payments import import_batch, make_bill, make_permit, ok, sql
from tests.support.permits import pdf_text
from tests.support.questions import agree


def title(pdf: bytes) -> str:
    return str(PdfReader(io.BytesIO(pdf)).metadata.title)


def test_a_statement_title_names_the_utility_the_period_and_which_one():
    from app.modules.utilities.statement_pdfs import render_utility_batch_pdf

    def bill(account, period="January 2027"):
        return {"account_number": account, "statement_meta": {"utility_name": "Oakridge Water", "service_period": period}}

    assert title(render_utility_batch_pdf([bill("A-1")])) == "Oakridge Water statement, January 2027, account A-1"
    assert title(render_utility_batch_pdf([bill("A-1"), bill("A-2")])) == "Oakridge Water statements, January 2027, 2 accounts"
    assert title(render_utility_batch_pdf([bill("A-1"), bill("A-2", "February 2027")])) == "Oakridge Water statements, 2 accounts"


def test_an_unpaid_bill_names_the_city_and_is_not_called_a_receipt(admin_client):
    ok(admin_client.put("/api/branding", json={"city_title": "City of Oakridge"}))
    bill = make_bill(admin_client)
    url = f"/api/payments/bills/{bill['id']}/receipt.pdf"
    pdf = admin_client.get(url).content
    text = pdf_text(pdf)
    assert text.startswith("CityofOakridge") and "BillingReceipt" not in text and "DocketHall" not in text
    assert title(pdf) == f"Bill — {bill['reference_number']}"
    ok(admin_client.post(f"/api/payments/bills/{bill['id']}/record-payment", json={"payment_amount": bill["amount_due"].lstrip("$")}))
    pdf = admin_client.get(url).content
    assert "BillingReceipt" in pdf_text(pdf) and title(pdf) == f"Billing Receipt — {bill['reference_number']}"


def test_the_subject_of_a_resolution_is_part_of_its_main_heading():
    from app.modules.agendas.agenda_pdf import render_legislative_document_pdf

    pdf = render_legislative_document_pdf(
        city_name="Oakridge", doc_kind="resolution", doc_number="2027-01", title="Snow removal", body="Approved.")
    roles = [role for role, *_ in _headings(pdf)]
    assert roles == ["H1"]


def _headings(pdf: bytes):
    found = []

    def walk(node):
        node = node.get_object() if hasattr(node, "get_object") else node
        if isinstance(node, list):
            for child in node:
                walk(child)
        elif hasattr(node, "get"):
            if str(node.get("/S", ""))[1:2] == "H":
                found.append((str(node["/S"])[1:],))
            walk(node.get("/K", []))

    walk(PdfReader(io.BytesIO(pdf)).trailer["/Root"]["/StructTreeRoot"])
    return found


@pytest.mark.parametrize("alt", ["Image; the original file gives no description", "Trail map (no description provided)"])
def test_the_apps_stand_in_for_a_description_is_reported_as_missing(alt):
    from app.pdf.check_worker import _alt_text_checks

    assert is_placeholder_alt(alt)
    picture = ('<img alt="%s" src="data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGP4z8AAAAMBAQDJ/pLvAAAAAElFTkSuQmCC"/>')
    pdf = render_pdf_ua("Pictures", "<h1>Pictures</h1>" + picture % alt)
    (check,) = _alt_text_checks(analyze_structure(PdfReader(io.BytesIO(pdf)))["figures"])
    assert check["status"] == "fail" and "no description" in check["detail"]


def test_a_section_with_no_text_does_not_point_to_a_book_that_has_none_either(admin_client):
    chapter = ok(admin_client.post("/api/codification/chapters", json={"code_prefix": "1", "title": "Streets"}), 201)["id"]
    section = ok(agree(admin_client, "POST", "/api/codification/sections", json={
        "chapter_id": chapter, "section_number": "1.1", "title": "Signs"}), 201)["id"]
    sql("UPDATE code_sections SET is_published = TRUE WHERE id = %s", section)
    text = pdf_text(admin_client.get(f"/api/codification/sections/{section}/pdf").content)
    assert "Nobodytextrecorded." in text and "officialCityCodePDF" not in text


@pytest.mark.parametrize("report", ["assessor", "inspector"])
def test_reports_print_long_descriptions_in_full(admin_client, applicant_client, report):
    permit = make_permit(admin_client, applicant_client)
    words = " ".join(f"word{n}" for n in range(60))
    sql("UPDATE permits SET status = 'issued', issued_at = now(), project_description = %s, review_notes = %s WHERE id = %s",
        words, words.replace("word", "note"), permit["id"])
    res = admin_client.get(f"/api/permits/reports/{report}.pdf")
    assert res.status_code == 200
    text = pdf_text(res.content)
    assert "word59" in text
    if report == "inspector":
        assert "note59" in text


def test_an_import_statement_batch_has_its_own_title(admin_client):
    batch = import_batch(admin_client, rows=2)["batch_id"]
    pdf = admin_client.get(f"/api/utilities/batches/{batch}/statements.pdf").content
    assert title(pdf).endswith("2 accounts") and "Municipal Utility Statements" not in title(pdf)


def test_letters_pasted_in_a_mathematical_style_become_plain_ones():
    """The font of our PDFs lacks them, and a screen reader spells them out one by one."""
    from app.pdf.ocr import normalize_raw_text
    from app.pdf.typesetting import typeset

    styled = "\U0001d400\U0001d420\U0001d41e\U0001d427\U0001d41d\U0001d41a \u210e"
    assert normalize_raw_text(styled) == "Agenda h"
    page = f'<html lang="en"><head><title>T</title></head><body><h1>{styled}</h1></body></html>'
    assert pdf_text(typeset(page)) == "Agendah"
