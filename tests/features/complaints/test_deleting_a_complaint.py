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
"""A deleted complaint is gone with everything residents sent."""

from tests.support.complaints import attach, audits, file_complaint, say, staff, stored
from tests.support.payments import ok, sql
from tests.support.questions import agree, question


def test_a_deleted_complaint_takes_its_files_and_messages_with_it(admin_client):
    kept = file_complaint(admin_client, "")
    ok(attach(admin_client, kept))
    before = stored()
    gone = file_complaint(admin_client, "")
    ok(attach(admin_client, gone, raw=b"a photo"))
    assert say(admin_client, gone).status_code in (200, 201)
    url = f"/api/complaints/{gone['id']}"
    assert ok(agree(admin_client, "DELETE", url)) == {"deleted": True, "id": gone["id"]}
    assert stored() == before
    assert admin_client.get(url).status_code == admin_client.delete(url).status_code == 404
    assert sql("SELECT count(*) FROM complaint_documents WHERE complaint_id = %s", gone["id"]) == (0,)
    assert ok(admin_client.get(f"/api/complaints/{kept['id']}"))["id"] == kept["id"]
    assert audits("complaints.deleted") == [("admin", "complaints.deleted", "complaints", gone["complaint_number"])]


def test_a_complaint_with_confidential_files_is_deleted_only_by_someone_who_may_see_them(admin_client, api_app):
    case = file_complaint(admin_client, "")
    ok(attach(admin_client, case, b"witness", "witness.txt", is_confidential="true"))
    before, url = stored(), f"/api/complaints/{case['id']}"
    clerk = staff(api_app, "complaints.manage", "complaints.delete")
    res = clerk.delete(url)
    assert res.status_code == 403
    assert "witness" not in res.text
    assert stored() == before
    assert ok(admin_client.get(url))["id"] == case["id"]

    trusted = staff(api_app, "complaints.manage", "complaints.delete", "complaints.view_private")
    asked = question(trusted.delete(url))
    assert asked["because"][0] == (
        "Its history, messages and reinspections and 1 file are deleted too. The person who complained is not told.")
    assert stored() == before
    ok(agree(trusted, "DELETE", url))
    ordinary = file_complaint(admin_client, "")
    ok(attach(admin_client, ordinary, is_confidential="false"))
    ok(agree(clerk, "DELETE", f"/api/complaints/{ordinary['id']}"))
