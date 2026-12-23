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

"""An adopted ordinance goes into the city code only where the city uses that module."""

import pytest

from tests.support.agendas import make_agenda
from tests.support.backup import make_chapter
from tests.support.modules import leave_out, switch_off
from tests.support.payments import ok, sql


@pytest.mark.parametrize("take_away", [switch_off, leave_out])
def test_nothing_is_adopted_into_a_city_code_that_is_off_or_gone(admin_client, monkeypatch, take_away):
    chapter = make_chapter(admin_client)
    agenda = make_agenda(admin_client, "Ordinance 5")
    url = f"/api/agendas/{agenda['id']}/items/{agenda['items'][0]['id']}/adopt-to-code"
    body = {"chapter_id": chapter, "section_number": "1-1", "ordinance_number": "5", "body": "Dogs must be leashed."}
    with monkeypatch.context() as patch:
        take_away(patch, "codification")
        res = admin_client.post(url, json=body)
    assert (res.status_code, res.json()["detail"]) == (404, 'Module "codification" is disabled')
    assert sql("SELECT count(*) FROM code_sections WHERE chapter_id = %s", chapter) == (0,)
    sql("UPDATE core_modules SET enabled = TRUE WHERE module_id = 'codification'")
    assert ok(admin_client.post(url, json=body))["action"] == "created"
