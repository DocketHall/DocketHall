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
"""Creating something that belongs to a record that has been deleted."""

import pytest

GONE = 999999


@pytest.mark.parametrize(("path", "sent"), [
    ("/api/codification/sections", {"chapter_id": GONE, "section_number": "1-1", "title": "Purpose"}),
    ("/api/agendas/backlog", {"title": "Sidewalks", "source_agenda_id": GONE}),
    ("/api/agendas/backlog", {"title": "Sidewalks", "source_item_id": GONE}),
])
def test_a_missing_parent_is_reported_as_not_found(admin_client, path, sent):
    res = admin_client.post(path, json=sent)
    assert res.status_code == 404, res.text
