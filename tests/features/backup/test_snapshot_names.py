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
import pytest


@pytest.mark.parametrize("key", ["backups/default/../oakridge/a.zip", "../a.zip", "backups/default/..", " ../a.zip"])
def test_a_snapshot_name_cannot_climb_out_of_its_folder(admin_client, key):
    assert admin_client.get("/api/backup/snapshots/download", params={"key": key}).status_code == 400
