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


"""Files that add an event to a resident's own calendar."""

import pytest

from tests.support.payments import ok


@pytest.mark.parametrize("newline", ["\r", "\n", "\r\n"])
def test_text_cannot_add_lines_to_the_file(admin_client, anon_client, newline):
    text = f"Fair{newline}ATTENDEE:pat@example.com"
    event = ok(admin_client.post("/api/calendar/events", json={
        "title": text, "event_date": "2030-01-15", "location": text, "description": text}), 201)
    res = anon_client.get("/api/calendar/public/ics", params={"kind": "event", "item_id": event["id"]})
    assert res.status_code == 200
    assert res.headers["x-content-type-options"] == "nosniff"
    lines = res.text.splitlines()
    assert [line.split(":")[0] for line in lines[-5:]] == ["SUMMARY", "LOCATION", "DESCRIPTION", "END", "END"]
    assert "SUMMARY:Fair\\nATTENDEE:pat@example.com" in lines
