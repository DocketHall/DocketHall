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

"""A complaint email leads to that complaint."""

import pytest

from tests.support.mail import SITE, collect, to
from tests.support.complaints import file_complaint, say
from tests.support.payments import sql


@pytest.fixture()
def sent(api_client, monkeypatch):
    return collect(monkeypatch)


@pytest.mark.parametrize("signed_in", [True, False])
def test_the_link_names_the_complaint(admin_client, anon_client, applicant_client, sent, signed_in):
    client, path = (applicant_client, "") if signed_in else (anon_client, "/public")
    email = "kai@example.com"
    made = file_complaint(client, path, complainant_email=email, complainant_name="Kai")
    number = sql("SELECT complaint_number FROM complaints WHERE id = %s", made["id"])[0]
    page = f"/app#my-complaints/{made['id']}" if signed_in else f"/#complaints/{number}"
    for change in (lambda: say(admin_client, made), lambda: admin_client.patch(f"/api/complaints/{made['id']}", json={"status": "informal_resolution"})):
        sent.clear()
        assert change().status_code in (200, 201)
        (mail,) = to(sent, email)
        assert f"{SITE}{page}" in mail["body"] and "informal_resolution" not in mail["subject"] + mail["body"]
