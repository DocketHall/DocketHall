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


"""A public demo does not take files into its records."""

import pytest


@pytest.mark.parametrize("path", ["/api/records/requests/1/fulfillment-file", "/api/records/1/files"])
def test_demo_sites_take_no_record_uploads(admin_client, monkeypatch, path):
    upload = {"file": ("a.pdf", b"%PDF-1.4\n%%EOF\n", "application/pdf")}
    monkeypatch.setenv("DEMO_MODE", "true")
    res = admin_client.post(path, files=upload)
    assert res.status_code == 403 and "demo" in res.json()["detail"]
