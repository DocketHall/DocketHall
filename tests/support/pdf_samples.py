"""One made-up sample of every form of every PDF the app makes, asked for the way a person asks for it.

The PDFs that need no database are made by e2e/a11y/tools/generate_pdf_ua_samples.py. Nothing here is a real city's data.
"""

import inspect
import io
import sys
from pathlib import Path

from PIL import Image

from tests.support.agendas import make_agenda
from tests.support.office import word
from tests.support.payments import import_batch, make_bill, make_permit, ok, sql, uid
from tests.support.permits import permit_with_status
from tests.support.questions import agree

SITE = "https://oakridge.example.gov"


def _pdf(client, url, **params) -> bytes:
    res = client.get(url, params=params)
    assert res.status_code == 200, f"{url}: {res.status_code} {res.text}"
    assert res.content.startswith(b"%PDF"), url
    return res.content


def office(admin):
    """The city's name, address and phone, which head the printed papers."""
    ok(admin.put("/api/branding", json={
        "city_title": "City of Oakridge", "office_address": "1 Town Sq\nOakridge, MN 55000", "office_phone": "651-555-0100"}))
    ok(admin.put("/api/pdf/settings", json={
        "contact_name": "Jo Lee", "contact_title": "ADA Coordinator",
        "contact_phone": "651-555-0101", "contact_email": "access@oakridge.example.gov"}))


def _inspect(admin, permit, result, kind="Final"):
    ok(admin.post(f"/api/permits/{permit['id']}/inspections", json={
        "inspection_type": kind, "result": result, "notes": "Handrail missing." if result == "failed" else ""}), 201)


def permit_papers(admin, applicant) -> dict[str, bytes]:
    """Summary, fee statement and receipt, both certificates of occupancy, and hearing letters."""
    permit = permit_with_status(admin, applicant, "issued", project_name="Porch", project_description="A new porch.\nBuilt of cedar.")
    ok(admin.patch(f"/api/permits/admin/uses/{permit['permit_use_id']}", json={"gives_occupancy": True}))
    base = f"/api/permits/{permit['id']}"
    found = {"permit_fee_statement.pdf": _pdf(applicant, f"{base}/receipt")}
    ok(admin.post(f"{base}/fees", json={"entry_type": "payment", "description": "Check", "amount_dollars": 100}), 201)
    found["permit_receipt.pdf"] = _pdf(applicant, f"{base}/receipt")
    _inspect(admin, permit, "passed")
    found["permit_summary.pdf"] = _pdf(applicant, f"{base}/pdf")
    found["certificate_of_occupancy.pdf"] = _pdf(applicant, f"{base}/certificate-of-occupancy")

    failed = permit_with_status(admin, applicant, "issued")
    _inspect(admin, failed, "passed", "Framing")
    _inspect(admin, failed, "failed")
    url = f"/api/permits/{failed['id']}/certificate-of-occupancy"
    ok(agree(admin, "POST", url, reason="Temporary use agreed"))
    found["certificate_of_occupancy_without_passing.pdf"] = _pdf(applicant, url)

    heard = make_permit(admin, applicant)
    ok(agree(admin, "PATCH", f"/api/permits/{heard['id']}", json={"planning_data": {
        "public_hearing_date": "2099-01-12", "hearing_time": "18:30", "hearing_place": "Council Chambers\n1 Town Sq",
        "hearing_comments_to": "planning@oakridge.example", "abutting_owners": [
            {"name": "Pat Neighbor", "address": "12 Elm St", "parcel_id": "P-12"},
            {"name": "Sam Neighbor", "address": "14 Elm St", "parcel_id": "P-14"},
        ]}}))
    found["hearing_letters.pdf"] = _pdf(admin, f"/api/permits/{heard['id']}/neighbor-notices-pdf")
    return found


def permit_reports(admin, applicant) -> dict[str, bytes]:
    permit = permit_with_status(admin, applicant, "issued")
    sql("UPDATE permits SET issued_at = now(), estimated_value_cents = 1200000 WHERE id = %s", permit["id"])
    _inspect(admin, permit, "passed")
    return {f"report_{name}.pdf": _pdf(admin, f"/api/permits/reports/{name}.pdf") for name in ("doli", "assessor", "inspector")}


def compliance_certificate_without_passing(admin) -> dict[str, bytes]:
    program = ok(admin.post("/api/permits/compliance-programs", json={"property_address": "1 Main St", "owner_name": "Kim Owner"}), 201)
    url = f"/api/permits/compliance-programs/{program['id']}/certificate"
    ok(agree(admin, "POST", url, reason="Sale closes before the inspection"))
    return {"compliance_certificate_without_passing.pdf": _pdf(admin, url)}


def violation_notices(admin) -> dict[str, bytes]:
    found = {}
    for name, cents in (("violation_notice.pdf", 0), ("violation_notice_with_citation.pdf", 15000)):
        complaint = sql(
            "INSERT INTO complaints (complaint_number, subject_property_address, subject_person_name, ordinance_section, "
            "nov_issued_at, nov_observed_violation, nov_required_action, citation_amount_cents) "
            "VALUES (%s, '1 Main St', 'Kim Owner', '4-2', now(), 'Grass over 12 inches.\nThe whole front yard.', "
            "'Mow the yard.', %s) RETURNING id", f"C-{uid()}", cents)
        found[name] = _pdf(admin, f"/api/complaints/{complaint[0]}/nov-pdf")
    return found


def bills(admin) -> dict[str, bytes]:
    """A statement batch, a utility bill's receipt, another bill's receipt, and the tax roll."""
    batch = import_batch(admin, rows=3, mailing_address_line1="1 Main St")["batch_id"]
    utility = sql("SELECT id FROM municipal_bills WHERE bill_type = 'utility' ORDER BY id LIMIT 1")[0]
    citation = make_bill(admin, description="Parked overnight.\nElm Street side.", service_address="12 Elm St")["id"]
    ok(admin.post("/api/utilities/accounts", json={
        "account_number": "A-1", "customer_name": "Water Customer", "service_address": "1 Elm St", "parcel_id": "PAR-1"}), 201)
    empty_roll = _pdf(admin, "/api/utilities/tax-certification.pdf")
    sql("UPDATE utility_accounts SET previous_balance_cents = 90000")
    return {
        "utility_statement_batch.pdf": _pdf(admin, f"/api/utilities/batches/{batch}/statements.pdf"),
        "utility_bill_receipt.pdf": _pdf(admin, f"/api/payments/bills/{utility}/receipt.pdf"),
        "citation_bill_receipt.pdf": _pdf(admin, f"/api/payments/bills/{citation}/receipt.pdf"),
        "tax_roll.pdf": _pdf(admin, "/api/utilities/tax-certification.pdf"),
        "tax_roll_empty.pdf": empty_roll,
    }


def form_submission(admin, anon) -> dict[str, bytes]:
    form = ok(agree(admin, "POST", "/api/forms", json={"title": "Park survey", "fields": [
        {"key": "name", "label": "Name", "type": "text"}, {"key": "story", "label": "Story", "type": "textarea"}]}), 201)["id"]
    made = ok(anon.post(f"/api/forms/public/{form}/submit", json={
        "responses": {"name": "Pat", "story": "We walk there.\nEvery day."}, "submitter_name": "Pat"}), 201)
    return {"form_submission.pdf": _pdf(admin, f"/api/forms/submissions/{made['id']}/pdf")}


def code_section(admin) -> dict[str, bytes]:
    chapter = ok(admin.post("/api/codification/chapters", json={"code_prefix": uid(), "title": "Streets"}), 201)["id"]

    def add(number, title, **over):
        return ok(agree(admin, "POST", "/api/codification/sections", json={
            "chapter_id": chapter, "section_number": number, "title": title, "is_published": True,
            "body": "1. Signs need a permit.\na. Temporary signs too.", **over}), 201)["id"]

    top = add("9", "Signs")
    size = add("9.1", "Size", parent_id=top)
    picture = io.BytesIO()
    Image.new("RGB", (200, 120), "#2563eb").save(picture, format="PNG")
    url = ok(admin.post(f"/api/codification/sections/{size}/images", files={"file": ("sign.png", picture.getvalue(), "image/png")}))["url"]
    ok(agree(admin, "PATCH", f"/api/codification/sections/{size}", json={"body": f"A sign may be this big.\n\n![Sign 4 feet wide and 2 feet high]({url})"}))
    return {"code_section.pdf": _pdf(admin, f"/api/codification/sections/{top}/pdf")}


def legislative_documents(admin) -> dict[str, bytes]:
    agenda = make_agenda(admin, "Snow removal contract")
    item = agenda["items"][0]["id"]
    found = {}
    for kind, number in (("resolution", "2027-01"), ("ordinance", "2027-02"), ("proclamation", ""), ("memo", "")):
        made = ok(admin.post(f"/api/agendas/{agenda['id']}/items/{item}/generate-document", json={
            "doc_kind": kind, "doc_number": number, "title": "Snow removal contract",
            "body": "WHEREAS the city plows its streets;\n\nNOW, THEREFORE, the contract is approved.",
            "signatory_primary": "Mayor", "signatory_secondary": "City Clerk"}), 201)
        doc = max(made["items"][0]["documents"], key=lambda d: d["id"])
        found[f"{kind}.pdf"] = _pdf(admin, f"/api/agendas/{agenda['id']}/documents/{doc['id']}/pdf")
    md_res = ok(admin.post(
        f"/api/agendas/{agenda['id']}/items/{item}/documents",
        files={"file": ("notes.md", b"# Meeting Notes\n\n## Actions\n\n- **Item 1:** Approved with *conditions*.\n", "text/markdown")},
        data={"title": "Meeting Notes"},
    ), 201)
    md_doc = max(md_res["items"][0]["documents"], key=lambda d: d["id"])
    found["attachment_markdown.pdf"] = _pdf(admin, f"/api/agendas/{agenda['id']}/documents/{md_doc['id']}/pdf")
    return found


def minutes_from_word(admin) -> dict[str, bytes]:
    """Old minutes that were a Word file when they were imported."""
    added = ok(admin.post("/api/agendas/past-meetings/files", files={"file": ("May 8.docx", word(), "application/octet-stream")}, data={
        "body": "City Council", "meeting_date": "2012-05-08", "file_kind": "minutes"}))
    return {"minutes_from_word.pdf": _pdf(admin, f"/api/agendas/{added['agenda_id']}/minutes.pdf")}


def every_sample(admin, applicant, anon) -> dict[str, bytes]:
    office(admin)
    found: dict[str, bytes] = {}
    for part in (
        permit_papers(admin, applicant), permit_reports(admin, applicant), compliance_certificate_without_passing(admin),
        violation_notices(admin), bills(admin), form_submission(admin, anon), code_section(admin), legislative_documents(admin),
        minutes_from_word(admin),
    ):
        assert not found.keys() & part.keys()
        found.update(part)
    return found


class BuildersRun:
    """Which of the app's functions were on the way to a PDF while this was open."""

    def __init__(self, monkeypatch):
        from weasyprint import HTML

        self.seen: set[tuple[str, str]] = set()
        write_pdf = HTML.write_pdf

        def noting(html, *args, **kwargs):
            frame = sys._getframe()
            while frame := frame.f_back:
                self.seen.add((str(Path(frame.f_code.co_filename).resolve()), frame.f_code.co_name))
            return write_pdf(html, *args, **kwargs)

        monkeypatch.setattr(HTML, "write_pdf", noting)


def app_folder() -> Path:
    import app

    return Path(inspect.getfile(app)).resolve().parent
