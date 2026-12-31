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


"""Downloads must not be guessed at by the browser or kept by shared caches."""

import json
import re

import pytest

from tests.support.payments import make_permit, ok, set_on_bill, sql, uid
from tests.support.permits import PDF, attach, pdf_text, permit_with_status
from tests.support.questions import agree

PRIVATE = {"x-content-type-options": "nosniff", "cache-control": "private, no-store"}


def assert_private(res):
    assert res.status_code == 200, res.text
    assert {k: res.headers.get(k) for k in PRIVATE} == PRIVATE


@pytest.mark.parametrize("path", ["export.csv", "import-template.csv", "parcels/import-template.csv", "contractors/import-template.csv"])
def test_permit_lists_download_privately(admin_client, path):
    assert_private(admin_client.get(f"/api/permits/{path}"))


@pytest.mark.parametrize("name", ["summary.csv", "doli.csv", "doli.pdf", "assessor.csv", "assessor.pdf", "inspector.csv", "inspector.pdf"])
def test_permit_reports_download_privately(admin_client, name):
    assert_private(admin_client.get(f"/api/permits/reports/{name}"))


@pytest.mark.parametrize("name", ["pdf", "receipt", "certificate-of-occupancy", "neighbor-notices-pdf"])
def test_permit_papers_download_privately_with_a_plain_name(admin_client, applicant_client, name):
    permit = permit_with_status(admin_client, applicant_client, "closed")
    sql("UPDATE permits SET permit_number = %s, planning_data = %s::jsonb WHERE id = %s", f'P "x"/{uid()}', json.dumps({
        "abutting_owners": [{"name": "Alex", "address": "", "parcel_id": ""}], "public_hearing_date": "2099-01-12", "hearing_time": "18:30", "hearing_place": "Town Hall",
        "hearing_comments_to": "PO Box 1"}), permit["id"])
    ok(admin_client.post(f"/api/permits/{permit['id']}/inspections", json={"inspection_type": "Final", "result": "passed"}), 201)
    res = admin_client.get(f"/api/permits/{permit['id']}/{name}")
    assert_private(res)
    # The name is the paper's title: the number's quotes and slash must not reach it.
    assert re.fullmatch(
        r"""inline; filename="[^"\\/]+\.pdf"(; filename\*=UTF-8''[A-Za-z0-9%._~-]+\.pdf)?""", res.headers["content-disposition"])


def test_uploaded_permit_files_download_privately(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client)
    doc = ok(attach(applicant_client, permit), 201)["documents"][0]
    assert_private(applicant_client.get(f"/api/permits/{permit['id']}/documents/{doc['id']}/download"))
    parcel = ok(admin_client.post("/api/permits/parcels", json={"parcel_id": f"P-{uid()}", "address": "1 Main St"}), 201)
    survey = ok(admin_client.post(f"/api/permits/parcels/{parcel['id']}/surveys", files={"file": ("s.pdf", PDF, "application/pdf")}), 201)
    assert_private(admin_client.get(f"/api/permits/surveys/{survey['id']}/download"))


def test_compliance_certificates_download_privately(admin_client):
    program = ok(admin_client.post("/api/permits/compliance-programs", json={"property_address": "1 Main St", "last_result": "passed"}), 201)
    assert_private(admin_client.get(f"/api/permits/compliance-programs/{program['id']}/certificate"))


def test_papers_point_to_the_citys_own_site(admin_client, applicant_client, monkeypatch):
    from app import tenancy
    from app.modules.permits.documents import permit_pdf

    monkeypatch.setenv("APP_BASE_URL", "https://platform.example.com")
    for module in (tenancy, permit_pdf):
        monkeypatch.setattr(module, "resolve_tenant_base_url", lambda: "https://oakridge.example.com")
    program = ok(admin_client.post("/api/permits/compliance-programs", json={"property_address": "1 Main St", "last_result": "passed"}), 201)
    permit = make_permit(admin_client, applicant_client)
    for path in (f"compliance-programs/{program['id']}/certificate", f"{permit['id']}/pdf"):
        text = pdf_text(admin_client.get(f"/api/permits/{path}").content)
        assert "https://oakridge.example.com/api/permits/public/verify?code=" in text and "platform.example.com" not in text


def test_the_public_permit_catalog_can_be_cached(anon_client):
    assert anon_client.get("/api/permits/public/catalog").headers["cache-control"].startswith("public, max-age=30")


def test_violation_notices_download_privately(admin_client):
    complaint = sql("INSERT INTO complaints (complaint_number, subject_property_address, nov_issued_at, nov_observed_violation) "
                    "VALUES (%s, '1 Main St', now(), 'Tall grass') RETURNING id", f"C-{uid()}")
    assert_private(admin_client.get(f"/api/complaints/{complaint[0]}/nov-pdf"))


def test_utility_files_download_privately(admin_client):
    set_on_bill(sql("INSERT INTO municipal_bills (reference_number, bill_type, amount_due_cents) "
                    "VALUES (%s, 'utility', 1000) RETURNING id", f"U-{uid()}")[0], batch_id="B1")
    for path in ("csv-template", "batches/B1/statements.pdf", "tax-certification.csv", "tax-certification.pdf"):
        assert_private(admin_client.get(f"/api/utilities/{path}"))


def test_city_code_pdfs_are_not_guessed_at(admin_client, anon_client):
    chapter = ok(admin_client.post("/api/codification/chapters", json={"code_prefix": uid(), "title": "Streets"}), 201)
    section = ok(agree(admin_client, "POST", "/api/codification/sections", json={
        "chapter_id": chapter["id"], "section_number": "1", "title": "Signs", "body": "Signs need a permit.", "is_published": True}), 201)
    for path in ("public/full.pdf", f"sections/{section['id']}/pdf"):
        res = anon_client.get(f"/api/codification/{path}")
        assert (res.status_code, res.headers["x-content-type-options"]) == (200, "nosniff")


def test_the_annual_fee_report_is_named_after_the_citys_current_year(admin_client, monkeypatch):
    from datetime import datetime

    from app.modules.permits.reports import doli as doli_reports

    monkeypatch.setattr(doli_reports, "city_now", lambda *_: datetime(2031, 1, 1))
    res = admin_client.get("/api/permits/reports/doli.csv")
    assert res.headers["content-disposition"] == 'attachment; filename="inspector-fee-report-2031-annual.csv"'
