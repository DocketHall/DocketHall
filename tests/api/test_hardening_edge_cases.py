"""Hardening, boundary-condition, CSV-injection, and backup-integrity tests."""
import io
import json
import uuid
import zipfile


def test_nonexistent_ids_return_404_not_500(admin_client):
    """Missing resource IDs across all core modules return 404 cleanly."""
    missing = 99999999
    assert admin_client.get(f"/api/agendas/{missing}").status_code == 404
    assert admin_client.delete(f"/api/agendas/{missing}").status_code == 404
    assert admin_client.get(f"/api/agendas/{missing}/packet.pdf").status_code == 404
    assert admin_client.get(f"/api/agendas/{missing}/minutes.pdf").status_code == 404
    assert admin_client.delete(f"/api/agendas/{missing}/minutes-pdf").status_code == 404
    assert admin_client.get(f"/api/permits/{missing}").status_code == 404
    assert admin_client.delete(f"/api/permits/{missing}").status_code == 404
    assert admin_client.patch(f"/api/complaints/{missing}", json={"status": "resolved"}).status_code == 404
    assert admin_client.patch(f"/api/records/requests/{missing}", json={"status": "fulfilled"}).status_code == 404
    assert admin_client.patch(f"/api/calendar/reservations/{missing}", json={"status": "approved"}).status_code == 404
    assert admin_client.delete(f"/api/forms/{missing}").status_code == 404


def test_malformed_dates_and_empty_uploads_rejected_cleanly(admin_client, anon_client):
    """Malformed dates, past deadlines, and empty/non-PDF uploads return 400/422, never 500."""
    # Past or invalid reservation date
    bad_res = anon_client.post(
        "/api/calendar/reservations/public",
        json={
            "facility_id": 1,
            "event_date": "not-a-date",
            "rental_mode": "full_day",
            "requester_name": "Test User",
            "requester_email": "test@example.com",
        },
    )
    assert bad_res.status_code in (400, 422)

    # Empty & non-PDF uploads to agenda packet-pdf and minutes-pdf
    ag = admin_client.post(
        "/api/agendas",
        json={"title": "Upload Validation Agenda", "body": "City Council", "meeting_date": "2026-11-01"},
    )
    assert ag.status_code == 201
    aid = ag.json()["id"]

    for endpoint in (f"/api/agendas/{aid}/packet-pdf", f"/api/agendas/{aid}/minutes-pdf"):
        empty = admin_client.post(endpoint, files={"file": ("empty.pdf", b"", "application/pdf")})
        assert empty.status_code == 400
        non_pdf = admin_client.post(endpoint, files={"file": ("evil.pdf", b"<script>alert(1)</script>", "application/pdf")})
        assert non_pdf.status_code == 400


def test_csv_exports_neutralize_formula_injection(admin_client, anon_client):
    """Formula-like user inputs in permits and forms are neutralized in CSV exports."""
    fid = admin_client.post(
        "/api/forms",
        json={
            "title": "CSV Safety Form",
            "slug": f"csv-safety-{uuid.uuid4().hex[:6]}",
            "fields": [{"key": "note", "label": "Note", "type": "text", "required": True}],
            "allow_anonymous": True,
            "is_public": True,
        },
    ).json()["id"]

    sub = anon_client.post(
        f"/api/forms/public/{fid}/submit",
        json={"responses": {"note": "=CMD|'/C calc'!A0"}},
    )
    assert sub.status_code == 201

    csv_resp = admin_client.get(f"/api/forms/{fid}/submissions.csv")
    assert csv_resp.status_code == 200
    assert "'=CMD" in csv_resp.text


def test_backup_export_includes_uploaded_minutes_pdf(admin_client):
    """Pre-made minutes PDFs are included in backup ZIP archives and database JSON."""
    ag = admin_client.post(
        "/api/agendas",
        json={"title": "Backup Minutes Agenda", "body": "City Council", "meeting_date": "2026-11-15"},
    )
    assert ag.status_code == 201
    aid = ag.json()["id"]

    from pypdf import PdfWriter

    _buf = io.BytesIO()
    _w = PdfWriter()
    _w.add_blank_page(width=612, height=792)
    _w.write(_buf)
    sample_pdf = _buf.getvalue()
    up = admin_client.post(
        f"/api/agendas/{aid}/minutes-pdf",
        files={"file": ("backup_minutes.pdf", sample_pdf, "application/pdf")},
        data={"override_reason": "Backup export test fixture"},
    )
    assert up.status_code == 200

    export = admin_client.get("/api/backup/export")
    assert export.status_code == 200
    zf = zipfile.ZipFile(io.BytesIO(export.content))
    names = zf.namelist()
    agendas_json = json.loads(zf.read("data/agendas.json"))
    row = next(a for a in agendas_json if a["id"] == aid)
    assert row["uploaded_minutes_name"] == "backup_minutes.pdf"
    assert row["uploaded_minutes_key"]
    assert any(row["uploaded_minutes_key"] in n for n in names)


def test_double_delete_is_safe_404(admin_client):
    """Deleting a resource twice returns 404 on the second call without raising 500."""
    ag = admin_client.post(
        "/api/agendas",
        json={"title": "Temp Delete Agenda", "body": "City Council", "meeting_date": "2026-12-01"},
    )
    assert ag.status_code == 201
    aid = ag.json()["id"]

    assert admin_client.delete(f"/api/agendas/{aid}").status_code == 200
    assert admin_client.delete(f"/api/agendas/{aid}").status_code == 404
