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


"""Checking and repairing PDFs is work for staff, and the help pages are for people who are signed in."""

import pytest

from tests.support.agendas import make_agenda
from tests.support.payments import ok
from tests.support.platform import PDF, sign_up


@pytest.mark.parametrize("path", ["check", "verapdf", "remediate", "accessible-html"])
def test_everyone_whose_uploads_are_checked_can_check_a_file_first(applicant_client, anon_client, path):
    def send(client):
        return client.post(f"/api/pdf/{path}", files={"file": ("a.pdf", PDF, "application/pdf")}).status_code

    assert (send(anon_client), send(applicant_client)) == (401, 403)
    assert send(sign_up("non_admin_staff", "gallery.manage")) == 403
    for permission in ("agendas.manage", "codification.manage", "complaints.manage", "notices.manage", "permits.manage", "records.manage", "settings.manage"):
        assert send(sign_up("non_admin_staff", permission)) not in (401, 403), permission


@pytest.mark.parametrize("permission", ["codification.manage", "notices.manage", "records.manage"])
def test_checking_files_does_not_open_the_requests_from_residents(api_client, permission):
    assert sign_up("non_admin_staff", permission).get("/api/pdf/remediation-requests").status_code == 403


def test_help_pages_need_a_signed_in_reader(anon_client, applicant_client):
    assert anon_client.get("/api/docs").status_code == 401
    assert applicant_client.get("/api/docs").status_code == 200


def test_a_file_attached_to_an_agenda_can_be_checked(admin_client):
    agenda = make_agenda(admin_client, "Budget")
    url = f"/api/agendas/{agenda['id']}"
    ok(admin_client.post(f"{url}/items/{agenda['items'][0]['id']}/documents", files={"file": ("a.txt", b"Budget", "text/plain")}), 201)
    document = ok(admin_client.get(url))["items"][0]["documents"][0]["id"]
    assert ok(admin_client.get(f"{url}/documents/{document}/compliance"))["checks"]
