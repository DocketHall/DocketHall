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


import pytest

from tests.support.permits import sign_up


@pytest.mark.parametrize(("role", "allowed"), [("admin", True), ("admin_staff", False)])
def test_only_administrators_manage_stored_files(api_app, role, allowed):
    client = sign_up(api_app, role, "settings.manage")
    for method, path in (
        ("get", "/api/backup/storage"), ("delete", "/api/backup/storage/object?key=missing"), ("post", "/api/backup/storage/purge-orphans"),
    ):
        assert (client.request(method, path).status_code != 403) == allowed, path
