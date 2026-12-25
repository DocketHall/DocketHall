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
import uuid

import pytest
from fastapi.testclient import TestClient

from tests.support.accounts import choose_own_password
from tests.support.payments import ok

NAME = "letter_from_robin.txt"


@pytest.fixture()
def staff(admin_client):
    def sign_in(*permissions):
        name = f"clerk_{uuid.uuid4().hex[:8]}"
        made = ok(admin_client.post("/api/users", json={
            "username": name, "role": "non_admin_staff", "email": f"{name}@example.com", "permissions": list(permissions)}), 201)
        client = TestClient(admin_client.app, headers={"X-Requested-With": "test"})
        choose_own_password(client, name, made["generated_password"])
        return client
    return sign_in


@pytest.mark.parametrize("when", ["at upload", "later"])
def test_the_history_names_a_confidential_file_only_to_people_who_may_see_it(admin_client, applicant_client, staff, when):
    case = ok(applicant_client.post("/api/complaints", json={"conduct_description": "Loud music"}))["id"]
    url = f"/api/complaints/{case}"
    ok(applicant_client.post(f"{url}/documents", files={"file": (NAME, b"Dear city", "text/plain")},
                             data={"is_confidential": str(when == "at upload").lower()}))
    (doc,) = ok(admin_client.get(url))["documents"]
    if when == "later":
        ok(admin_client.patch(f"{url}/documents/{doc['id']}", json={"is_confidential": True}))

    without, trusted = staff("complaints.manage"), staff("complaints.manage", "complaints.view_private")
    for path in (url, "/api/complaints"):
        assert NAME not in without.get(path).text
        assert NAME in trusted.get(path).text
    history = ok(without.get(url))["activity"]
    assert "Document added" in [a["note"] for a in history]
