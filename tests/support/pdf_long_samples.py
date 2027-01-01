"""PDFs made from long, wide, empty and typed data, each with what must be found in it.

Nothing here is a real city's data. tests/features/documents/test_long_wide_and_empty_samples.py checks them, and
says how to write them to a folder.
"""

from dataclasses import dataclass, field
import io

from app.values.money import format_cents
from tests.support.days import day
from tests.support.payments import import_batch, ok, sql, uid
from tests.support.pdf_samples import _pdf, office
from tests.support.permits import permit_with_status, sign_up
from tests.support.questions import agree

SITE = "https://oakridge.example.gov"
TYPED = (
    "Please do all of these:\n- Mow the front and back yard\n- Remove the old tires\n  - including those behind the shed\n"
    "1. Call the office\n2. Ask for a reinspection\n\nJ. Smith will visit."
)
TYPED_AS_READ = "\n".join(line.strip().removeprefix("- ") for line in TYPED.splitlines())
LONG_NAME = "Christopherson-Vandenberghe Construction and Remodeling Company of Greater Oakridge"
LONG_EMAIL = "accounts.payable.and.receivable.department@christopherson-vandenberghe-construction.example"
UNBROKEN = "Wolfeschlegelsteinhausenbergerdorff" * 3
STREETS = ("Elm St", "North Lake Washington Boulevard Northwest, Apartment 1204B", "Oak Rd", "Martin Luther King Junior Memorial Parkway")


@dataclass
class Sample:
    """A PDF and what it was made from."""

    pdf: bytes
    rows: list[tuple[str, ...]] = field(default_factory=list)  # each is one row of a table, found by its first cell
    more_rows: int = 0  # rows of its tables that are not in `rows`, such as totals
    parts: int = 1  # how many tables a wide one is split into: each names every row
    words: tuple[str, ...] = ()  # said somewhere
    unsaid: tuple[str, ...] = ()
    no_table: bool = False
    typed: str = ""  # typed text as it must be read, without its bullets
    times_typed: int = 0


def _many_permits(admin, applicant, count: int, **template) -> list[dict]:
    """Copies of one issued permit, no two alike."""
    first = permit_with_status(admin, applicant, "issued", **template)
    made = []
    for n in range(1, count + 1):
        over = {
            "permit_number": f"BP-{n:04d}",
            "property_address": f"{100 + n} {STREETS[n % len(STREETS)]}",
            "applicant_name": f"Applicant {n:04d}",
            "contractor_name": "" if n % 3 else f"{LONG_NAME} {n:04d}",
            "contractor_license": "" if n % 3 else f"BC{100000 + n}",
            "owner_name": "" if n % 5 == 0 else f"Owner {n:04d}",
            "estimated_value_cents": n * 125000,
            "project_description": f"Job {n:04d}: replace the roof and the windows of the house.",
            "status": "closed" if n % 4 == 0 else "issued",
        }
        sql(
            "INSERT INTO permits SELECT (jsonb_populate_record(p, %s::jsonb || jsonb_build_object("
            "'id', nextval(pg_get_serial_sequence('permits', 'id')), 'issued_at', now(), "
            "'verify_code', gen_random_uuid(), 'closed_at', CASE WHEN %s THEN now() END))).* FROM permits p WHERE id = %s",
            _json(over), n % 4 == 0, first["id"])
        made.append(over)
    sql("DELETE FROM permits WHERE id = %s", first["id"])
    return made


def _json(value) -> str:
    import json

    return json.dumps(value)


def reports(admin, applicant, count: int = 61) -> dict[str, Sample]:
    """The three permit reports: long, and with one permit whose description is taller than a page."""
    empty = {
        f"empty_report_{name}.pdf": Sample(_pdf(admin, f"/api/permits/reports/{name}.pdf"), words=("No matching permits.",), no_table=True)
        for name in ("doli", "assessor", "inspector")
    }
    permits = _many_permits(admin, applicant, count)
    tall = "\n".join(f"Step {n:03d} of the work." for n in range(1, 91))
    sql("UPDATE permits SET project_description = %s WHERE permit_number = 'BP-0030'", tall)
    permits[29]["project_description"] = " ".join(tall.split())
    ok(admin.put("/api/permits/reports/doli/config", json={"include_contractor_license": True}))  # the fourteenth column
    doli = [
        (p["permit_number"], (p["contractor_name"] or p["applicant_name"]), p["contractor_license"] or "Not recorded",
         p["property_address"], format_cents(p['estimated_value_cents'])) for p in permits
    ]
    assessor = [
        (p["permit_number"], p["owner_name"] or "Not recorded", p["property_address"], format_cents(p['estimated_value_cents']), p["project_description"])
        for p in permits
    ]
    inspected = [
        (p["permit_number"], p["property_address"],
         " / ".join(filter(None, (p["applicant_name"], p["contractor_name"]))),
         p["project_description"], "None")
        for p in permits if p["status"] == "issued"
    ]
    return {
        **empty,
        "long_wide_report_doli.pdf": Sample(_pdf(admin, "/api/permits/reports/doli.pdf"), doli, more_rows=1),
        "long_wide_report_assessor.pdf": Sample(_pdf(admin, "/api/permits/reports/assessor.pdf"), assessor, more_rows=1),
        "long_wide_report_inspector.pdf": Sample(_pdf(admin, "/api/permits/reports/inspector.pdf"), inspected),
    }


def _add_accounts(count: int) -> list[tuple[str, ...]]:
    """Overdue utility accounts. Returns the row that the tax roll must have for each."""
    rows = []
    for n in range(1, count + 1):
        customer = f"{LONG_NAME} {n:04d}" if n % 7 == 0 else f"Customer {n:04d}"
        address = f"{100 + n} {STREETS[n % len(STREETS)]}"
        balance = 100 + n
        sql("INSERT INTO utility_accounts (account_number, customer_name, service_address, parcel_id, previous_balance_cents) "
            "VALUES (%s, %s, %s, %s, %s) RETURNING id", f"A-{n:05d}", customer, address, f"P-{n:05d}", balance * 100)
        rows.append((f"P-{n:05d}", address, f"A-{n:05d}", customer, f"${balance:,}.00"))
    return rows


def tax_rolls(admin, count: int = 120) -> dict[str, Sample]:
    empty = _pdf(admin, "/api/utilities/tax-certification.pdf")
    rows = _add_accounts(count)
    return {
        "empty_tax_roll.pdf": Sample(empty, words=("nothing to certify",), unsaid=("Signature", "I hereby certify"), no_table=True),
        "long_tax_roll.pdf": Sample(_pdf(admin, "/api/utilities/tax-certification.pdf"), rows, words=("Signature", f"Accounts: {count}")),
    }


def statement(meters: int, **over) -> dict:
    readings = [
        {"meter_id": f"M-{n:02d}", "prev_date": "11/01/2026", "cur_date": "12/01/2026", "prev_read_display": f"{1000 * n:,}",
         "cur_read_display": f"{1000 * n + 100 + n:,}", "consumption_display": str(100 + n)} for n in range(1, meters + 1)
    ]
    charges = [("Water", "$24.00"), ("Sewer", "$22.50"), ("Storm water", "$8.00"), ("Base fee", "$20.00"), ("State fee", "$1.00"),
               ("Street lights", "$9.00")]
    return {
        "account_number": "A-100", "amount_due": "$84.50", "due_date": "2027-01-15",
        "line_items": [{"label": label, "amount": amount} for label, amount in charges],
        "statement_meta": {
            "utility_name": "Exampleville Utilities", "utility_address_line1": "1 Town Sq", "utility_address_line2": "Exampleville, MN 55000",
            "customer_name": "Pat Customer", "mailing_address_line1": "12 Elm St", "mailing_address_line2": "Exampleville, MN 55000",
            "billing_phone": "651-555-0100", "water_emergency_phone": "651-555-0101", "sewer_emergency_phone": "651-555-0102",
            "billing_date": "12/01/2026", "billing_cycle": "Monthly", "service_address": "12 Elm St", "service_period": "November 2026",
            "rates_applied": "Residential", "meter_readings": readings,
            "total_consumption_display": f"{sum(100 + n for n in range(1, meters + 1)):,}" if meters else "",
            "adjustments_display": "—", "after_due_date_amount": "$88.73", "promo_notice": "Go paperless.",
            "payable_to": "City of Exampleville", "remit_to_name": "City of Exampleville", "remit_to_address_line1": "1 Town Sq",
            "remit_to_address_line2": "Exampleville, MN 55000", **over,
        },
    }


def statements(admin) -> dict[str, Sample]:
    from app.modules.utilities.statement_pdfs import render_utility_batch_pdf

    def rows(meters):
        readings = [
            (f"M-{n:02d}", "11/01/2026", "12/01/2026", f"{1000 * n:,}", f"{1000 * n + 100 + n:,}", str(100 + n)) for n in range(1, meters + 1)
        ]
        return [*readings, ("Water", "$24.00"), ("Sewer", "$22.50"), ("Storm water", "$8.00"), ("Total Due", "$84.50")]

    # The account's facts (7), the balance (3), the other charges (3) and the total of the meters
    found = {
        f"statement_{n}_meters.pdf": Sample(render_utility_batch_pdf([statement(n)]), rows(n), more_rows=7 + 3 + 3 + 1)
        for n in (2, 6, 20)
    }
    assert admin.put("/api/utilities/settings", json={"water_zero_ok": True, "sewer_zero_ok": True}).status_code == 200
    batch = import_batch(admin, rows=70, mailing_address_line1="1 Main St", meter_id="M-1", prev_read="100", cur_read="180",
                         prev_date="11/01/2026", cur_date="12/01/2026", due_date="2027-01-15")["batch_id"]
    numbers = _column("SELECT account_number FROM municipal_bills WHERE bill_type = 'utility' ORDER BY id")
    found["statement_batch_70.pdf"] = Sample(_pdf(admin, f"/api/utilities/batches/{batch}/statements.pdf"), words=tuple(numbers))
    nothing = {"account_number": "A-101", "amount_due": "$0.00", "due_date": "", "line_items": [], "statement_meta": {
        "utility_name": "Exampleville Utilities", "customer_name": "Pat Customer", "total_consumption_display": "0"}}
    found["statement_without_charges_or_meters.pdf"] = Sample(
        render_utility_batch_pdf([nothing]), words=("No meter readings are listed.",), unsaid=("Meter ID", "Remit To"))
    names = {"customer_name": UNBROKEN, "utility_name": UNBROKEN, "service_address": LONG_EMAIL, "mailing_address_line1": LONG_EMAIL}
    found["long_names_statement.pdf"] = Sample(render_utility_batch_pdf([statement(2, **names)]), words=(UNBROKEN, LONG_EMAIL))
    return found


def _column(query: str) -> list[str]:
    from app.db import pool

    with pool.connection() as conn:
        return [next(iter(row.values())) if isinstance(row, dict) else row[0] for row in conn.execute(query).fetchall()]


def hearing_letters(admin, applicant) -> dict[str, Sample]:
    permit = permit_with_status(admin, applicant, "submitted")
    url = f"/api/permits/{permit['id']}"
    refused = admin.get(f"{url}/neighbor-notices-pdf")
    assert refused.status_code == 400 and "neighbor" in refused.text  # nobody to write to: a reason, and no empty PDF
    owners = [
        {"name": f"{LONG_NAME} {n:02d}" if n % 9 == 0 else f"Neighbor {n:02d}", "address": f"{n} {STREETS[n % 4]}", "parcel_id": f"P-{n:02d}"}
        for n in range(1, 61)
    ]
    ok(admin.patch(url, json={"planning_data": {
        "public_hearing_date": day(), "hearing_time": "18:30", "hearing_place": "Council Chambers\n1 Town Sq",
        "hearing_comments_to": "planning@oakridge.example", "abutting_owners": owners}}))
    rows = [(o["name"], o["address"], o["parcel_id"]) for o in owners]
    return {"hearing_letters_60_owners.pdf": Sample(_pdf(admin, f"{url}/neighbor-notices-pdf"), rows)}


def typed_text(admin, applicant, anon) -> dict[str, Sample]:
    """The same typed list wherever somebody can type one."""
    from app.modules.agendas.agenda_pdf import build_minutes_pdf, render_legislative_document_pdf
    from app.modules.agendas.agenda_pdf.packet_and_minutes import build_agenda_packet_pdf

    complaint = sql(
        "INSERT INTO complaints (complaint_number, subject_property_address, subject_person_name, nov_issued_at, "
        "nov_observed_violation, nov_required_action) VALUES (%s, '1 Main St', 'Kim Owner', now(), "
        "'Grass over 12 inches.\nThe whole front yard.', %s) RETURNING id", f"C-{uid()}", TYPED)[0]
    permit = permit_with_status(admin, applicant, "issued", project_name="Porch", project_description=TYPED)
    base = f"/api/permits/{permit['id']}"
    ok(admin.post(f"{base}/inspections", json={"inspection_type": "Framing", "result": "failed", "notes": TYPED}), 201)
    sql("UPDATE permits SET review_notes = %s WHERE id = %s", TYPED, permit["id"])
    form = ok(agree(admin, "POST", "/api/forms", json={"title": "Park survey", "fields": [
        {"key": "name", "label": "Name", "type": "text"}, {"key": "story", "label": "Story", "type": "textarea"},
        {"key": "more", "label": "Anything else", "type": "textarea"}]}), 201)["id"]
    sent = ok(anon.post(f"/api/forms/public/{form}/submit", json={"responses": {
        "name": "Pat", "story": TYPED, "more": "We walk there.\nEvery day.\n\nThank you."}, "submitter_name": "Pat"}), 201)
    agenda = {
        "id": 1, "title": "Regular Meeting", "body": "City Council", "meeting_date": "2027-03-01", "minutes_status": "approved",
        "minutes_attendance": TYPED, "minutes_notes": TYPED,
        "items": [{"id": 1, "position": 1, "title": "Budget", "section": "New Business", "description": TYPED,
                   "recommended_motion": TYPED, "minutes_notes": TYPED, "documents": []}],
    }
    prefs = {"city_name": "Exampleville", "footer_disclosures": TYPED, "other_notes": TYPED, "include_item_cover_sheets": True}
    empty = {**agenda, "items": [], "minutes_attendance": "", "minutes_notes": ""}
    plain = {"city_name": "Exampleville"}

    def files(_key):
        raise KeyError(_key)

    return {
        "typed_violation_notice.pdf": Sample(_pdf(admin, f"/api/complaints/{complaint}/nov-pdf"), typed=TYPED_AS_READ, times_typed=1),
        "typed_permit_summary.pdf": Sample(_pdf(admin, f"{base}/pdf"), typed=TYPED_AS_READ, times_typed=3),
        "typed_form_submission.pdf": Sample(_pdf(admin, f"/api/forms/submissions/{sent['id']}/pdf"), typed=TYPED_AS_READ, times_typed=1),
        "typed_agenda_packet.pdf": Sample(build_agenda_packet_pdf(agenda, files, preferences=prefs), typed=TYPED_AS_READ, times_typed=4),
        "typed_minutes.pdf": Sample(build_minutes_pdf(agenda, files, preferences=prefs), typed=TYPED_AS_READ, times_typed=4),
        "typed_resolution.pdf": Sample(render_legislative_document_pdf(
            city_name="Exampleville", doc_kind="resolution", doc_number="2027-01", title="Snow removal contract",
            body=f"WHEREAS the city plows its streets;\n\n{TYPED}"), typed=TYPED_AS_READ, times_typed=1),
        "empty_agenda_packet.pdf": Sample(build_agenda_packet_pdf(empty, files, preferences=plain), words=("No agenda items.",), no_table=True),
        "empty_minutes.pdf": Sample(build_minutes_pdf(empty, files, preferences=plain), words=("No agenda items were recorded.", "Verify online"),
                                    unsaid=("Roll Call", "General Meeting Notes", "Attest"), no_table=True),
        "long_names_resolution.pdf": Sample(render_legislative_document_pdf(
            city_name=UNBROKEN, doc_kind="resolution", doc_number="2027-02", title=f"Contract with {LONG_NAME} {UNBROKEN}",
            body=f"Send bills to {LONG_EMAIL}.", signatory_primary=f"{LONG_NAME} {UNBROKEN}", signatory_secondary=UNBROKEN),
            words=(LONG_NAME, LONG_EMAIL)),
    }


def _grid(columns: int, rows: int) -> tuple[list[str], list[list[str]]]:
    """Names and values that say where they belong, as a listener would need."""
    names = ["Zone", *(f"Use {n:02d}" for n in range(2, columns + 1))]
    return names, [[f"Zone {r:02d}", *(f"r{r:02d}c{c:02d}" for c in range(2, columns + 1))] for r in range(1, rows + 1)]


def wide_tables() -> dict[str, Sample]:
    """A spreadsheet and a table of the City Code with 20 columns, and a packet that holds the spreadsheet."""
    from app.modules.agendas.agenda_pdf import build_agenda_packet_pdf, render_single_document_pdf
    from app.modules.codification.code_pdfs import build_full_code_pdf
    from openpyxl import Workbook

    names, values = _grid(20, 60)
    wide = "\n".join(",".join(row) for row in [names, *values]).encode()
    code = "\n".join("|" + "|".join(row) + "|" for row in [names, ["---"] * 20, *values])
    rows = [tuple(row) for row in values]
    book = Workbook()
    book.active.title = "Nothing here"
    book.create_sheet("Only names").append(["Fee", "Amount"])
    fees = book.create_sheet("Fees")
    for row in (["Fee", "Amount"], ["Permit", 100], ["Appeal", 125]):
        fees.append(row)
    sheets = io.BytesIO()
    book.save(sheets)
    documents = [
        {"id": 1, "position": 1, "title": "Uses by zone", "filename": "uses.csv", "doc_type": "CSV", "object_key": "uses"},
        {"id": 2, "position": 2, "title": "Fees", "filename": "fees.xlsx", "doc_type": "XLSX", "object_key": "fees"},
    ]
    item = {"id": 1, "position": 1, "title": "Zoning study", "section": "New Business", "description": TYPED, "documents": documents}
    agenda = {"id": 1, "title": "Regular Meeting", "body": "City Council", "meeting_date": "2027-03-01", "items": [item]}
    stored = {"uses": wide, "fees": sheets.getvalue()}
    zoning = {"id": 1, "code_prefix": "Ch. 1", "title": "Zoning", "description": "", "sections": [
        {"id": 1, "section_number": "1.1", "title": "Uses by zone", "summary": "", "body": f"Uses are listed here.\n\n{code}"}]}
    signs = {"id": 2, "code_prefix": "Ch. 2", "title": "Signs", "description": "", "sections": []}
    return {
        "wide_spreadsheet.pdf": Sample(render_single_document_pdf(item, documents[0], wide), rows, parts=3),
        "wide_code_table_and_empty_chapter.pdf": Sample(
            build_full_code_pdf("Exampleville", [zoning, signs], {}, SITE, lambda _: None), rows, parts=3, words=("No published sections.",)),
        "empty_sheets_spreadsheet.pdf": Sample(
            render_single_document_pdf(item, documents[1], sheets.getvalue()), [("Permit", "100"), ("Appeal", "125")],
            words=("(Empty sheet)", "No rows are shown under these column names")),
        "wide_agenda_packet.pdf": Sample(build_agenda_packet_pdf(agenda, stored.__getitem__, preferences={
            "city_name": "Exampleville", "include_item_cover_sheets": True}), rows, more_rows=2, parts=3, typed=TYPED_AS_READ, times_typed=1),
    }


def long_and_odd_samples(admin, anon) -> dict[str, Sample]:
    office(admin)
    from app.main import app

    applicant = sign_up(app)
    return {
        **reports(admin, applicant), **tax_rolls(admin), **statements(admin), **hearing_letters(admin, applicant),
        **typed_text(admin, applicant, anon), **wide_tables(),
    }


# ------------------------------------------------------------------ very long: minutes of work and a gigabyte of memory


def code_book_of_500_pages() -> Sample:
    from app.modules.codification.code_pdfs import build_full_code_pdf

    clause = "No person shall leave snow or ice on a sidewalk for more than twenty-four hours after it stops falling. "
    chapters, words = [], []
    for c in range(1, 32):
        sections = []
        for s in range(1, 41):
            mark = f"Mark{c:02d}x{s:02d}"
            words.append(mark)
            body = f"1. {mark}. {clause * 5}\na. {clause * 3}\nb. {clause * 3}\n2. {clause * 5}"
            sections.append({"id": c * 1000 + s, "section_number": f"{c}.{s:02d}", "title": f"Rule {s} of chapter {c}", "summary": "", "body": body})
        chapters.append({"id": c, "code_prefix": f"Ch. {c}", "title": f"Chapter {c}", "description": "", "sections": sections})
    return Sample(build_full_code_pdf("Exampleville", chapters, {}, SITE, lambda _: None), words=tuple(words))


def packet_at_its_limit() -> Sample:
    """More attachments than a packet holds, so the last are named and left out."""
    from app.modules.agendas.agenda_pdf import build_agenda_packet_pdf

    line = "The council will consider the contract for snow removal and the report of the public works director. "
    text = "\n\n".join(line * 8 for _ in range(370)).encode()  # about 290,000 characters: just under the limit of one file
    table = ("Fee,Amount,Note\n" + "".join(f"Fee {n:03d},${n}.00,Set by resolution\n" for n in range(1, 301))).encode()
    items = [
        {"id": n, "position": n, "title": f"Item {n:02d}", "section": "New Business", "description": "", "documents": [
            {"id": n * 10 + 1, "position": 1, "title": f"Report {n:02d}", "filename": f"report{n}.txt", "doc_type": "TEXT", "object_key": "text"},
            {"id": n * 10 + 2, "position": 2, "title": f"Fees {n:02d}", "filename": f"fees{n}.csv", "doc_type": "CSV", "object_key": "table"},
        ]} for n in range(1, 17)
    ]
    agenda = {"id": 1, "title": "Regular Meeting", "body": "City Council", "meeting_date": "2027-03-01", "items": items}
    pdf = build_agenda_packet_pdf(agenda, {"text": text, "table": table}.__getitem__, preferences={
        "city_name": "Exampleville", "include_item_cover_sheets": True})
    named = tuple(f"{n}.{at} {title} {n:02d}" for n in range(1, 17) for at, title in ((1, "Report"), (2, "Fees")))
    return Sample(pdf, words=(*named, "Packet truncated"))


def report_of_thousands(admin, applicant, count: int = 2500) -> Sample:
    permits = _many_permits(admin, applicant, count)
    rows = [(p["permit_number"], p["property_address"]) for p in permits[:2000]]
    return Sample(
        _pdf(admin, "/api/permits/reports/doli.pdf"), rows, more_rows=1,
        words=(f"Only the first 2,000 of {count:,} permits are listed here",), unsaid=("BP-2001",))


def tax_roll_of_thousands(admin, count: int = 3100) -> dict[str, Sample]:
    rows = _add_accounts(count)
    return {
        f"big_tax_roll_part_{part}.pdf": Sample(
            _pdf(admin, "/api/utilities/tax-certification.pdf", part=part), listed, words=(f"Part {part} of 2",))
        for part, listed in ((1, rows[:3000]), (2, rows[3000:]))
    }
