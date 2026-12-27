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

"""The city's accessibility contact is told which document a request is about."""

from app.db import pool
from app.pdf_accessibility.request_emails import _document_lines
from tests.features.documents.test_accessible_versions import plain_pdf, set_policy
from tests.support.mail import SITE, collect, to
from tests.support.payments import ok
from tests.support.questions import agree

REQUESTS = "/api/pdf/public/remediation-requests"
CONTACT = "ada@city.example"


def told(sent) -> str:
    (mail,) = to(sent, CONTACT)
    sent.clear()
    return mail["body"]


def test_a_stored_document_or_the_page_is_named(admin_client, anon_client, monkeypatch):
    sent = collect(monkeypatch)
    set_policy(admin_client, contact_email=CONTACT)
    record = ok(agree(admin_client, "POST", "/api/records", json={"title": "Water rates", "category": "Report", "is_public": True}), 201)["id"]
    try:
        res = admin_client.post(f"/api/records/{record}/files", files={"file": ("rates.pdf", plain_pdf(), "application/pdf")},
                                data={"override_reason": "Test upload of an untagged file"})
        fid = res.json()["files"][0]["id"]

        def ask(**fields):
            ok(anon_client.post(REQUESTS, json={"document_title": "Buy cheap watches", "requester_phone": "555-0100", **fields}))
            return told(sent)

        body = ask(source_type="record", source_id=fid)
        assert "Document: " in body and "rates.pdf" in body and f"{SITE}/" in body.split("Document: ")[1]
        assert "watches" not in body
        assert f"Asked from this page of your site: {SITE}/records" in ask(document_url="/records")
        for elsewhere in ("//evil.example/x", "/a b", "https://evil.example/x"):
            body = ask(document_url=elsewhere)
            assert "evil.example" not in body and "/a b" not in body
            assert "The request itself names the document." in body
        ok(admin_client.patch(f"/api/records/{record}", json={"is_public": False}))
        with pool.connection() as conn:  # a record the public may not see is not named to whoever asks
            assert _document_lines(conn, "record", fid, "") == "The request itself names the document."
    finally:
        set_policy(admin_client, contact_email="")
        agree(admin_client, "DELETE", f"/api/records/{record}")
