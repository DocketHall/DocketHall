"""API tests for ADA / PDF accessibility remediation, HTML companion, and site-wide audit."""
from __future__ import annotations

import base64
import io

from reportlab.pdfgen import canvas


def _make_bare_pdf(pages: list[str]) -> bytes:
    """Generate a multi-page PDF with selectable text but no Title, Lang, DisplayDocTitle, or Outlines."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    for text in pages:
        c.drawString(72, 720, text)
        c.showPage()
    c.save()
    return buf.getvalue()


def test_pdf_remediate_and_accessible_html(admin_client):
    raw_pdf = _make_bare_pdf([
        "Page one municipal budget overview with sufficient selectable text.",
        "Page two capital projects summary with sufficient selectable text.",
    ])

    res = admin_client.post(
        "/api/pdf/remediate",
        data={"title": "Annual Budget 2026", "language": "en-US", "run_ocr": "false"},
        files={"file": ("budget.pdf", raw_pdf, "application/pdf")},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["after"]["score"] > body["before"]["score"]
    after_checks = {c["id"]: c["status"] for c in body["after"]["checks"]}
    assert after_checks["title"] == "pass"
    assert after_checks["language"] == "pass"
    assert after_checks["bookmarks"] == "pass"
    assert after_checks["text"] == "pass"
    decoded = base64.b64decode(body["pdf_base64"])
    assert decoded.startswith(b"%PDF-")

    html_res = admin_client.post(
        "/api/pdf/accessible-html",
        data={"title": "Annual Budget 2026"},
        files={"file": ("budget.pdf", raw_pdf, "application/pdf")},
    )
    assert html_res.status_code == 200, html_res.text
    html_body = html_res.json()
    assert html_body["page_count"] == 2
    assert "Annual Budget 2026" in html_body["html"]
    assert "municipal budget overview" in html_body["html"]


def test_site_wide_pdf_audit_and_in_place_remediation(admin_client, applicant_client, anon_client):
    assert anon_client.get("/api/pdf/audit").status_code == 401
    assert applicant_client.get("/api/pdf/audit").status_code == 403

    # Create a city notice and attach a bare PDF lacking accessibility metadata
    notice = admin_client.post(
        "/api/notices",
        json={
            "title": "Public Hearing Water Rates",
            "category": "public_notice",
            "body": "Notice of public hearing.",
            "is_published": True,
        },
    )
    assert notice.status_code in (200, 201), notice.text
    nid = notice.json()["id"]

    bare = _make_bare_pdf(["Public hearing notice regarding municipal water rates and schedule."])
    blocked = admin_client.post(
        f"/api/notices/{nid}/attachment",
        files={"file": ("hearing_notice.pdf", bare, "application/pdf")},
    )
    assert blocked.status_code == 422, blocked.text

    att = admin_client.post(
        f"/api/notices/{nid}/attachment",
        files={"file": ("hearing_notice.pdf", bare, "application/pdf")},
        data={"override_reason": "Uploading bare PDF for remediation test"},
    )
    assert att.status_code == 200, att.text

    audit = admin_client.get("/api/pdf/audit?module=City+Notices")
    assert audit.status_code == 200, audit.text
    items = [it for it in audit.json()["items"] if it["source_type"] == "notice" and it["source_id"] == nid]
    assert len(items) == 1
    before_score = items[0]["score"]

    rem = admin_client.post(
        "/api/pdf/audit/remediate",
        json={"source_type": "notice", "source_id": nid, "title": "Public Hearing Water Rates", "run_ocr": False},
    )
    assert rem.status_code == 200, rem.text
    assert rem.json()["after"]["score"] > before_score

    html_view = admin_client.get(f"/api/pdf/audit/notice/{nid}/html")
    assert html_view.status_code == 200, html_view.text
    assert "municipal water rates" in html_view.json()["html"]
