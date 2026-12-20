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

"""API integration regression tests for Round 7 security review fixes."""

import uuid


def test_agenda_adopt_and_archive_require_target_module_permissions(admin_client, anon_client):
    suffix = uuid.uuid4().hex[:8]
    uname = f"agenda_only_{suffix}"
    u_res = admin_client.post(
        "/api/users",
        json={
            "username": uname,
            "email": f"{uname}@example.com",
            "role": "read_only",
            "permissions": ["agendas.manage"],
        },
    )
    assert u_res.status_code == 201, u_res.text
    pw = u_res.json()["generated_password"]

    ag = admin_client.post(
        "/api/agendas",
        json={"title": f"Council {suffix}", "body": "City Council", "meeting_date": "2026-10-01"},
    )
    assert ag.status_code == 201, ag.text
    agenda_id = ag.json()["id"]

    it = admin_client.post(
        f"/api/agendas/{agenda_id}/items",
        json={"title": "Ordinance 2026-99", "description": "Test ordinance"},
    )
    assert it.status_code == 201, it.text
    item_id = it.json()["items"][0]["id"]

    # Sign in as agenda-only staff
    login = anon_client.post("/api/login", json={"username": uname, "password": pw})
    assert login.status_code == 200, login.text

    # Must be denied when adopting to City Code without codification.manage
    adopt_res = anon_client.post(
        f"/api/agendas/{agenda_id}/items/{item_id}/adopt-to-code",
        json={"chapter_id": 1, "section_number": "1.99", "ordinance_number": "Ord 2026-99"},
    )
    assert adopt_res.status_code == 403, adopt_res.text

    # Must be denied when archiving to Public Records without records.manage
    arch_res = anon_client.post(
        f"/api/agendas/{agenda_id}/items/{item_id}/archive-to-records",
        json={"title": "Archived Ordinance", "category": "Ordinance"},
    )
    assert arch_res.status_code == 403, arch_res.text


def test_notice_pdf_upload_rejects_invalid_magic_bytes(admin_client):
    created = admin_client.post(
        "/api/notices",
        json={"title": f"Notice {uuid.uuid4().hex[:6]}", "category": "news", "is_published": True},
    )
    assert created.status_code == 201, created.text
    notice_id = created.json()["id"]

    # Spoofed .pdf extension with non-PDF bytes must be rejected
    bad = admin_client.post(
        f"/api/notices/{notice_id}/attachment",
        files={"file": ("spoofed.pdf", b"<html><script>alert(1)</script></html>", "application/pdf")},
    )
    assert bad.status_code == 400, bad.text

    # Valid PDF succeeds with admin override_reason (strict policy is default)
    import io
    from pypdf import PdfWriter

    buf = io.BytesIO()
    w = PdfWriter()
    w.add_blank_page(width=612, height=792)
    w.write(buf)
    good = admin_client.post(
        f"/api/notices/{notice_id}/attachment",
        files={"file": ("real.pdf", buf.getvalue(), "application/pdf")},
        data={"override_reason": "Magic-bytes test fixture upload"},
    )
    assert good.status_code == 200, good.text


def test_stripe_checkout_rejects_spoofed_host_when_app_base_url_unset(anon_client, monkeypatch):
    from app.payments import stripe_routes

    monkeypatch.delenv("APP_BASE_URL", raising=False)
    monkeypatch.setattr(stripe_routes, "_get_active_stripe_secrets", lambda: ("sk_test_123", "whsec_123", "usd"))

    res = anon_client.post(
        "/api/payments/checkout",
        json={"item_type": "bill", "item_id": 1, "reference_number": "REF-1"},
        headers={"Host": "evil.attacker.example", "Origin": "https://evil.attacker.example"},
    )
    assert res.status_code == 400, res.text
    assert "APP_BASE_URL" in res.text


def test_stripe_webhook_rejects_unknown_tenant_slug_with_404(anon_client, monkeypatch):
    monkeypatch.setenv("MULTI_TENANT", "true")
    res = anon_client.post(
        "/api/payments/webhook",
        json={
            "type": "checkout.session.completed",
            "data": {"object": {"metadata": {"tenant_slug": "nonexistent_city_xyz"}}},
        },
    )
    assert res.status_code == 404, res.text
