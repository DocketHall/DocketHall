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

"""Requests that need a utility account and its bills take the account first, so they cannot block each other forever."""
import io
import uuid

from fastapi.testclient import TestClient
from pypdf import PdfWriter

from tests.support.accounts import choose_own_password
from tests.support.agendas import make_agenda, patch_agenda
from tests.support.payments import ok
from tests.support.questions import agree


def name_categories(admin, *, final):
    ok(admin.put("/api/agendas/preferences", json={"categories": [
        {"name": "In-Progress Agendas", "warn_on_leave": False}, {"name": "Adopted", "warn_on_leave": final}]}))


def test_agendas_already_in_a_category_that_becomes_final_keep_their_packet(admin_client, anon_client, monkeypatch):
    monkeypatch.setattr("app.pdf_accessibility.companions.enforce_pdf_upload_policy", lambda *_, **__: None)
    name = f"clerk_{uuid.uuid4().hex[:8]}"
    made = ok(admin_client.post("/api/users", json={
        "username": name, "role": "non_admin_staff", "email": f"{name}@example.com", "permissions": ["agendas.manage"]}), 201)
    clerk = TestClient(admin_client.app, headers={"X-Requested-With": "test"})
    choose_own_password(clerk, name, made["generated_password"])
    out, writer = io.BytesIO(), PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.write(out)

    agenda = make_agenda(admin_client)["id"]
    url = f"/api/agendas/{agenda}/packet-pdf"

    def upload(client):
        return agree(client, "POST", url, files={"file": ("packet.pdf", out.getvalue(), "application/pdf")})

    name_categories(admin_client, final=False)
    patch_agenda(admin_client, agenda, status="Adopted")
    ok(upload(clerk))
    before = anon_client.get(f"/api/agendas/public/{agenda}").status_code
    name_categories(admin_client, final=True)
    assert upload(clerk).status_code == 409
    assert clerk.delete(url).status_code == 409
    assert anon_client.get(f"/api/agendas/public/{agenda}").status_code == before  # still not published
    ok(upload(admin_client))
    ok(agree(admin_client, "DELETE", url))
