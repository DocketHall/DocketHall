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

"""Making and changing agendas through the API."""

import uuid

from tests.support.days import day
from tests.support.questions import agree

# A meeting that the public can still write about and sign up to speak at.
COMING = "2090-03-01"
# A meeting that has taken place, so its minutes can be approved.
HELD = "2026-03-01"


def make_agenda(client, *item_titles, **fields):
    body = {"title": f"Meeting {uuid.uuid4().hex[:6]}", "body": "City Council", "meeting_date": day(60), **fields}
    res = agree(client, "POST", "/api/agendas", json=body)
    assert res.status_code == 201, res.text
    agenda = res.json()
    for title in item_titles:
        agenda = client.post(f"/api/agendas/{agenda['id']}/items", json={"title": title, "section": "New Business"}).json()
    return agenda


def patch_agenda(client, agenda_id, **fields):
    """Change it, and say yes to publishing or withdrawing it, whatever the notice given."""
    res = agree(client, "PATCH", f"/api/agendas/{agenda_id}", reason="Emergency meeting", json=fields)
    assert res.status_code == 200, res.text
    return res.json()


def finalize(client, agenda_id):
    return patch_agenda(client, agenda_id, status="Finalized Agendas")


def get_agenda(client, agenda_id):
    return client.get(f"/api/agendas/{agenda_id}").json()
