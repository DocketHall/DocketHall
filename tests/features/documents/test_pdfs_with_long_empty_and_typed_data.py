"""Generated PDFs stay whole and truthful when the data is long, wide, missing or typed as a list."""

import io

import pymupdf
from pypdf import PdfReader
import pytest

from tests.support.payments import import_batch, sql, uid
from tests.support.permits import permit_with_status


def _words(pdf: bytes) -> str:
    with pymupdf.open(stream=pdf, filetype="pdf") as doc:
        return " ".join(" ".join(page.get_text().split()) for page in doc)


def _off_the_page(pdf: bytes) -> list[str]:
    with pymupdf.open(stream=pdf, filetype="pdf") as doc:
        return [
            word[4] for page in doc for word in page.get_text("words", clip=pymupdf.INFINITE_RECT())
            if word[2] > page.rect.width + 1 or word[0] < -1
        ]


def _tags(pdf: bytes) -> list[str]:
    found, waiting, seen = [], [PdfReader(io.BytesIO(pdf)).trailer["/Root"]["/StructTreeRoot"]], set()
    while waiting:
        node = waiting.pop().get_object()
        if isinstance(node, list):
            waiting.extend(node)
        elif isinstance(node, dict) and id(node) not in seen:
            seen.add(id(node))
            found += [str(node["/S"])[1:]] if "/S" in node else []
            waiting += [node["/K"]] if "/K" in node else []
    return found


def _report(rows, **kwargs) -> bytes:
    from app.modules.permits.report_pdf import render_landscape_table_pdf

    headers = ["Permit #", "Permit Type", "Name", "License #", "Project Address", "Issued", "Valuation", "City Fee",
               "75%", "Plan Ck.", "75%", "Surcharge", "Paid", "Finaled"]
    return render_landscape_table_pdf("Permit report", "2026", headers, rows, **kwargs)


ROW = ["BP-2026-00001", "Residential Building Permit", "owner@" + "a" * 60 + ".example", "BC123456",
       "12345 North Lake Washington Boulevard Northwest, Apartment 1204B", "12/31/2026", "$1,250,000.00", "$12,500.00",
       "$9,375.00", "$8,125.00", "$6,093.75", "$625.00", "x", "12/31/2026"]


def test_a_wide_report_keeps_every_column_on_the_page():
    pdf = _report([ROW])
    assert _off_the_page(pdf) == []
    assert "$1,250,000.00" in _words(pdf)  # an amount is not broken over two lines


def test_a_long_report_says_what_it_leaves_out(monkeypatch):
    from app.modules.permits import report_pdf

    monkeypatch.setattr(report_pdf, "_MAX_PDF_REPORT_ROWS", 2)
    pdf = _report([["BP-1"] * 14, ["BP-2"] * 14, ["BP-3"] * 14], totals=["Totals", *[""] * 13])
    said = _words(pdf)
    assert "Only the first 2 of 3 permits are listed here" in said
    assert "BP-3" not in said
    assert "Totals" in said


def test_an_empty_report_has_a_sentence_and_no_table():
    pdf = _report([], totals=["Totals", *[""] * 13])
    assert "No matching permits." in _words(pdf)
    assert "Table" not in _tags(pdf)


def test_a_typed_list_is_a_list_and_an_initial_is_not():
    from app.pdf.lists import typed_html

    assert typed_html("Bring:\n- a map\n- a pen\n\nJ. Smith will\nchair.") == (
        "<p>Bring:</p><ul><li>a map</li><li>a pen</li></ul><p>J. Smith will<br/>chair.</p>"
    )
    assert typed_html("1. Mow\n2) Rake", label="Action") == (
        '<p><strong>Action:</strong></p><ol style="list-style-type:none"><li>1. Mow</li><li>2) Rake</li></ol>'
    )


def test_a_typed_list_in_a_table_cell_is_tagged_as_a_list():
    from app.pdf.ua import kv_table_html, render_pdf_ua

    pdf = render_pdf_ua("Answers", kv_table_html([("Story", "We saw:\n- a fox\n- an owl")]))
    assert _tags(pdf).count("LI") == 2


def test_a_wide_code_table_is_printed_in_parts_that_each_name_their_rows():
    from app.modules.codification.body_html import code_body_html

    header = "|".join(["Use", *(f"Zone {n}" for n in range(1, 15))])
    html = "".join(code_body_html(f"|{header}|\n|{'---|' * 15}\n|Shop|{'P|' * 14}"))
    assert html.count("<table") == 2
    assert html.count("Shop") == 2
    assert "<caption>Columns 9 to 15 of 15</caption>" in html


def test_a_spreadsheet_with_only_column_names_and_a_very_long_cell_are_explained():
    from app.modules.agendas.agenda_pdf.doc_renderers import render_csv_body_html

    assert "No rows are shown under these column names" in render_csv_body_html(b"Name,Amount\n")
    assert "<table" not in render_csv_body_html(b"Name,Amount\n")
    cut = render_csv_body_html(b"Name,Note\nPat," + b"word " * 400)
    assert "[cut]" in cut and "Open the original attachment" in cut


@pytest.mark.parametrize("meters", [1, 2])
def test_an_ordinary_utility_statement_is_one_page(meters):
    from app.payments.bill_pdfs import render_utility_batch_pdf

    address = {"mailing_address_line1": "12 Elm St", "mailing_address_line2": "Oakridge, MN 55000"}
    reading = {"meter_id": "M-1", "prev_date": "11/01/2026", "cur_date": "12/01/2026", "consumption_display": "100"}
    pdf = render_utility_batch_pdf([{
        "account_number": "A-1", "amount_due": "$84.50", "due_date": "2027-03-15",
        "line_items": [{"label": f"Charge {n}", "amount": "$1.00"} for n in range(5)],
        "statement_meta": {
            **address, "utility_name": "City Utilities", "utility_address_line1": "1 Town Sq", "customer_name": "Pat",
            "billing_phone": "651-555-0100", "water_emergency_phone": "651-555-0101", "sewer_emergency_phone": "651-555-0102",
            "billing_date": "12/01/2026", "billing_cycle": "Monthly", "service_address": "12 Elm St",
            "service_period": "November 2026", "rates_applied": "Residential", "meter_readings": [reading] * meters,
            "total_consumption_display": "200", "after_due_date_amount": "$90.00", "promo_notice": "Go paperless.",
            "payable_to": "City of Oakridge", "remit_to_name": "City of Oakridge", "remit_to_address_line1": "1 Town Sq",
        },
    }])
    with pymupdf.open(stream=pdf, filetype="pdf") as doc:
        assert len(doc) == 1


def test_an_empty_tax_roll_has_no_table_and_nothing_to_sign(admin_client):
    pdf = admin_client.get("/api/utilities/tax-certification.pdf").content
    said = _words(pdf)
    assert "nothing to certify" in said
    assert "I hereby certify" not in said
    assert "Table" not in _tags(pdf)


def test_a_statement_without_addresses_has_no_empty_labels(admin_client):
    batch = import_batch(admin_client, mailing_address_line1="", mailing_address_line2="", customer_name="Pat")["batch_id"]
    said = _words(admin_client.get(f"/api/utilities/batches/{batch}/statements.pdf").content)
    assert "Remit To" not in said


def test_typed_bullets_on_a_notice_and_a_permit_are_lists(admin_client, applicant_client):
    typed = "- Mow the lawn\n- Remove the tires"
    complaint = sql(
        "INSERT INTO complaints (complaint_number, subject_property_address, nov_issued_at, nov_observed_violation, "
        "nov_required_action) VALUES (%s, '1 Main St', now(), 'Tall grass.', %s) RETURNING id", f"C-{uid()}", typed)[0]
    assert _tags(admin_client.get(f"/api/complaints/{complaint}/nov-pdf").content).count("LI") == 2
    permit = permit_with_status(admin_client, applicant_client, "issued", project_description=typed)
    assert _tags(applicant_client.get(f"/api/permits/{permit['id']}/pdf").content).count("LI") >= 2


def test_a_code_chapter_with_no_sections_says_so():
    from app.modules.codification.code_pdfs import build_full_code_pdf

    chapter = {"id": 1, "code_prefix": "Ch. 9", "title": "Signs", "description": "", "sections": []}
    pdf = build_full_code_pdf("Oakridge", [chapter], {}, "https://oakridge.example.gov", lambda _: None)
    assert "No published sections." in _words(pdf)


def test_unbroken_long_names_stay_on_the_page():
    from app.modules.agendas.agenda_pdf.packet_and_minutes import render_legislative_document_pdf
    from app.modules.codification.body_html import code_body_html
    from app.pdf.ua import kv_table_html, render_pdf_ua

    name = "Wolfeschlegelsteinhausenbergerdorff" * 4
    body = kv_table_html([(name, "x")]) + "".join(code_body_html(f"|A|B|\n|---|---|\n|{name}|{name}|"))
    assert _off_the_page(render_pdf_ua("Names", body)) == []
    resolution = render_legislative_document_pdf(
        city_name=name, doc_kind="resolution", doc_number="1", title=name, body=name,
        signatory_primary=name, signatory_secondary=name,
    )
    assert _off_the_page(resolution) == []


def test_a_packet_leaves_out_tables_that_would_not_fit_and_names_them(monkeypatch):
    from app.modules.agendas.agenda_pdf import packet_and_minutes

    monkeypatch.setattr(packet_and_minutes, "html_to_pdf_bytes", lambda html, **_: html)
    monkeypatch.setattr(packet_and_minutes, "_MAX_PACKET_HTML_CHARS", 3000)
    documents = [
        {"id": n, "position": n, "title": f"Fees {n}", "filename": "fees.csv", "doc_type": "CSV", "object_key": "k"}
        for n in (1, 2)
    ]
    agenda = {"id": 1, "title": "Meeting", "items": [{"position": 1, "title": "Budget", "documents": documents}]}
    html = packet_and_minutes.build_agenda_packet_pdf(agenda, lambda _: b"Fee,Amount\n" + b"Permit,1\n" * 5)
    assert html.count("<table") == 1  # twelve cells fit, twenty-four do not
    assert html.count("Packet truncated") == 1 and "1.2 Fees 2</h3>" in html


def test_a_large_workbook_names_the_sheets_it_leaves_out(monkeypatch):
    from openpyxl import Workbook

    from app.modules.agendas.agenda_pdf import doc_renderers

    monkeypatch.setattr(doc_renderers, "_MAX_WORKBOOK_CELLS", 100)
    book = Workbook()
    book.active.title = "First"
    for _ in range(40):
        book.active.append(["a", "b"])
    book.create_sheet("Second").append(["c"])
    out = io.BytesIO()
    book.save(out)
    html = doc_renderers.render_xlsx_body_html(out.getvalue())
    assert "Not shown here, because the workbook is too large: Second." in html


def test_a_photo_is_not_turned_into_a_png():
    from PIL import Image

    from app.modules.agendas.agenda_pdf.doc_renderers import image_attachment_html

    out = io.BytesIO()
    Image.new("RGB", (20, 20), "green").save(out, format="JPEG")
    assert 'src="data:image/jpeg;base64,' in image_attachment_html({"title": "Trail"}, out.getvalue())


def test_a_report_with_very_long_text_or_too_many_permits_says_so(monkeypatch):
    from app.modules.permits import report_pdf

    monkeypatch.setattr(report_pdf, "_MAX_PDF_REPORT_CHARS", 100)
    monkeypatch.setattr(report_pdf, "_MOST_PERMITS_READ", 3)
    said = _words(_report([["BP-1"] * 14, ["BP-2"] * 14, ["BP-3"] * 14]))
    assert "Only the first 1 of 3 permits are listed here" in said
    assert "it reached that limit" in said


def test_a_long_tax_roll_is_printed_in_parts(admin_client, monkeypatch):
    from app.modules.utilities import tax_certification

    accounts = [
        {"parcel_id": f"P-{n}", "service_address": "1 Elm St", "account_number": f"A-{n}", "customer_name": "Pat",
         "utility_balance": 10.0, "admin_fee": 0.0, "total_certified": 10.0}
        for n in (1, 2, 3)
    ]
    monkeypatch.setattr(tax_certification, "_ACCOUNTS_PER_PDF", 2)
    monkeypatch.setattr(tax_certification, "_load_tax_roll_for_export", lambda *_: ({}, accounts, False))
    said = _words(admin_client.get("/api/utilities/tax-certification.pdf?part=2").content)
    assert "Part 2 of 2: accounts 3 to 3 of 3, totaling $10.00." in said
    assert "Accounts: 3" in said and "A-3" in said and "A-1" not in said
    assert admin_client.get("/api/utilities/tax-certification.pdf?part=3").status_code == 404


def test_the_lines_typed_in_a_spreadsheet_cell_and_a_code_summary_are_kept():
    from app.modules.agendas.agenda_pdf.doc_renderers import render_csv_body_html
    from app.modules.codification.code_pdfs import build_full_code_pdf

    assert "<td>12 Elm St<br/>Unit 4</td>" in render_csv_body_html(b'Name,Address\nPat,"12 Elm St\nUnit 4"\n')
    section = {"id": 1, "section_number": "1", "title": "Signs", "summary": "Two kinds:\n- wall\n- yard", "body": "Text."}
    chapter = {"id": 1, "code_prefix": "Ch. 9", "title": "Signs", "description": "", "sections": [section]}
    assert _tags(build_full_code_pdf("Oakridge", [chapter], {}, "", lambda _: None)).count("LBody") == 2  # the two bullets; the contents are tagged as contents


def test_a_wide_word_table_is_printed_in_parts_that_each_name_their_rows():
    from app.modules.agendas.agenda_pdf.office_html import table_html

    def cell(text, **spans):
        return {"html": text, "colspan": 1, "rowspan": 1, **spans}

    rows = [
        [cell("Use", rowspan=2), cell("Zones", colspan=13)],
        [cell(f"Z{n}") for n in range(1, 14)],
        [cell("Shop"), *(cell("P") for _ in range(13))],
    ]
    html = table_html(rows, 2)
    assert html.count("<table") == 3
    assert html.count('<th scope="row">Shop</th>') == 3
    assert "<caption>Columns 8 to 13 of 14</caption>" in html
    assert html.count('colspan="6">Zones') == 2 and '<th scope="col">Zones</th>' in html


def test_the_inspection_summary_says_when_the_read_limit_cut_it_short(admin_client, applicant_client, monkeypatch):
    from app.modules.permits import inspector_reports

    permit_with_status(admin_client, applicant_client, "issued")
    monkeypatch.setattr(inspector_reports, "_MOST_INSPECTION_PERMITS", 1)
    res = admin_client.get("/api/permits/reports/inspector.pdf?inspector=nobody-by-this-name")
    assert "it reached that limit" in _words(res.content)
