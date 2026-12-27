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


"""Where the city does not run its own server, only the host's support account reaches the server itself."""

import pytest

from tests.support.platform import nothing_leaves_this_computer, outside_calls_blocked  # noqa: F401
from tests.support.questions import agree

SUPPORT = {"username": "support@example.com", "password": "Sup3rS3cretSupport!"}


@pytest.mark.parametrize(("method", "path", "body"), [
    ("POST", "/api/backup/run-retention", {}),
    ("GET", "/api/backup/snapshots/download?key=backup.zip", None),
    ("POST", "/api/integrations/email/test", {"to_email": "pat@example.com"}),
    ("POST", "/api/integrations/google-cloud/validate", {}),
])
def test_only_the_host_reaches_backups_and_server_settings(admin_client, anon_client, monkeypatch, method, path, body):
    monkeypatch.setenv("MANAGED_HOSTING", "true")
    monkeypatch.setenv("PLATFORM_SUPPORT_USERNAME", SUPPORT["username"])
    monkeypatch.setenv("PLATFORM_SUPPORT_PASSWORD", SUPPORT["password"])
    refused = admin_client.request(method, path, json=body)
    assert (refused.status_code, refused.json()["detail"]) == (403, "This setting is managed by your hosting provider.")
    assert anon_client.post("/api/login", json=SUPPORT).status_code == 200
    assert agree(anon_client, method, path, json=body).status_code in (200, 400, 404)
