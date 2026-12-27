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

"""Checking and repairing PDFs is heavy work: only a few run at once, and never where they would stop other requests."""

import asyncio
import io

import pytest
from pypdf import PdfWriter

from tests.support.agendas import make_agenda
from tests.support.integrations import all_taken, places_left
from tests.support.payments import ok
from tests.support.questions import agree


def _blank_pdf():
    out, writer = io.BytesIO(), PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.write(out)
    return out.getvalue()


PDF = _blank_pdf()


def agenda_with_text(admin):
    agenda = make_agenda(admin, "Budget")
    url = f"/api/agendas/{agenda['id']}"
    document = ok(admin.post(f"{url}/items/{agenda['items'][0]['id']}/documents", files={"file": ("a.txt", b"Budget", "text/plain")}), 201)
    return url, document


def notice(admin):
    number = ok(agree(admin, "POST", "/api/notices", json={"title": "Hearing", "body": "Text"}), 201)["id"]
    ok(agree(admin, "POST", f"/api/notices/{number}/attachment", files={"file": ("a.pdf", PDF, "application/pdf")}, reason="A test run"))
    return number


def record_file(admin):
    record = ok(agree(admin, "POST", "/api/records", json={"title": "Lease"}), 201)["id"]
    made = ok(agree(admin, "POST", f"/api/records/{record}/files", files={"file": ("a.pdf", PDF, "application/pdf")}, reason="A test run"), 201)
    return made["files"][0]["id"]


def attached(admin):
    url, _ = agenda_with_text(admin)
    return f"{url}/documents/{ok(admin.get(url))['items'][0]['documents'][0]['id']}/compliance"


UPLOAD = {"file": ("a.pdf", PDF, "application/pdf")}
CHECKS = {
    "record": lambda admin: ("GET", f"/api/records/files/{record_file(admin)}/compliance", {}),
    "packet": lambda admin: ("GET", f"{agenda_with_text(admin)[0]}/packet.pdf/compliance", {}),
    "minutes": lambda admin: ("GET", f"{agenda_with_text(admin)[0]}/minutes.pdf/compliance", {}),
    "attachment": lambda admin: ("GET", attached(admin), {}),
    "audit": lambda admin: ("GET", "/api/pdf/audit", {}),
}
REPAIRS = {
    "uploaded": lambda admin: ("POST", "/api/pdf/remediate", {"files": UPLOAD}),
    "uploaded to web page": lambda admin: ("POST", "/api/pdf/accessible-html", {"files": UPLOAD}),
    "stored": lambda admin: ("POST", "/api/pdf/audit/remediate", {"json": {"source_type": "notice", "source_id": notice(admin)}}),
    "stored to web page": lambda admin: ("GET", f"/api/pdf/audit/notice/{notice(admin)}/html", {}),
}
JOBS = {**CHECKS, **REPAIRS}


def places(name):
    """The (take, give back) pairs of the places for one city and for the whole server."""
    from app.pdf import check as pdf_check
    from app.pdf_accessibility import remediate as pdf_remediate

    city, server = (
        (pdf_check._TENANT_CHECK_LIMITER, pdf_check._PDF_CHECK_SEMAPHORE) if name in CHECKS
        else (pdf_remediate._TENANT_OCR_LIMITER, pdf_remediate._PDF_OCR_SEMAPHORE)
    )
    return {"city": (lambda: city.acquire("default"), lambda: city.release("default")),
            "server": (lambda: server.acquire(blocking=False), server.release)}


@pytest.mark.parametrize("whose", ["city", "server"])
@pytest.mark.parametrize("name", JOBS)
def test_a_job_is_refused_while_every_place_is_taken(admin_client, name, whose):
    method, url, sent = JOBS[name](admin_client)
    with all_taken(*places(name)[whose]) as count:
        assert 1 <= count <= 4
        refused = admin_client.request(method, url, **sent)
        assert refused.status_code in (429, 503) and "retry shortly" in refused.json()["detail"]
    ok(agree(admin_client, method, url, **sent))


@pytest.mark.parametrize("fails", [False, True])
@pytest.mark.parametrize("name", JOBS)
def test_a_job_gives_its_places_back(admin_client, monkeypatch, name, fails):
    from app.modules.agendas import packets
    from app.modules.records import files
    from app.pdf_accessibility import remediate as pdf_remediate, stored_audit

    method, url, sent = JOBS[name](admin_client)
    before = [places_left(*p) for p in places(name).values()]
    if fails:
        def fail(*_, **__):
            raise RuntimeError("worker lost")

        for module in (files, packets):
            monkeypatch.setattr(module, "check_pdf_compliance", fail)
        monkeypatch.setattr(stored_audit, "setup_warnings", fail)
        monkeypatch.setattr(pdf_remediate, "remediate_pdf_bytes", fail)
        monkeypatch.setattr(pdf_remediate, "pdf_to_accessible_html", fail)
        with pytest.raises(RuntimeError, match="worker lost"):
            agree(admin_client, method, url, **sent)
    else:
        ok(agree(admin_client, method, url, **sent))
    assert [places_left(*p) for p in places(name).values()] == before


@pytest.mark.parametrize("name", REPAIRS)
def test_repairs_do_not_hold_up_other_requests(admin_client, monkeypatch, name):
    from app.pdf_accessibility import remediate as pdf_remediate

    ran_beside_the_server = []

    def note(real):
        def run(*args, **kwargs):
            try:
                asyncio.get_running_loop()
                ran_beside_the_server.append(False)
            except RuntimeError:
                ran_beside_the_server.append(True)
            return real(*args, **kwargs)
        return run

    for work in ("remediate_pdf_bytes", "pdf_to_accessible_html"):
        monkeypatch.setattr(pdf_remediate, work, note(getattr(pdf_remediate, work)))
    method, url, sent = JOBS[name](admin_client)
    ok(agree(admin_client, method, url, **sent))
    assert ran_beside_the_server and all(ran_beside_the_server)
