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


import re

import pytest

from tests.support.agendas import make_agenda
from tests.support.modules import leave_out, switch_off
from tests.support.payments import ok, sql, uid
from tests.support.questions import agree


def test_an_item_whose_file_is_missing_is_not_archived(admin_client):
    agenda = ok(agree(admin_client, "POST","/api/agendas", json={"title": "Council", "body": "City Council", "meeting_date": "2030-06-01"}), 201)["id"]
    item = ok(admin_client.post(f"/api/agendas/{agenda}/items", json={"title": "Paving"}), 201)["items"][0]["id"]
    sql("INSERT INTO agenda_documents (agenda_item_id, position, title, filename, content_type, size_bytes, sha256, object_key) "
        "VALUES (%s, 1, 'Contract', 'contract.pdf', 'application/pdf', 1, '', %s)",
        item, f"gone/{uid()}.pdf")
    before = sql("SELECT count(*) FROM repository_documents")
    res = admin_client.post(f"/api/agendas/{agenda}/items/{item}/archive-to-records", json={"category": "Contract"})
    assert res.status_code == 404
    assert sql("SELECT count(*) FROM repository_documents") == before


@pytest.mark.parametrize("take_away", [switch_off, leave_out])
def test_nothing_is_archived_into_records_that_are_off_or_gone(admin_client, monkeypatch, take_away):
    agenda = make_agenda(admin_client, "Paving contract")
    url = f"/api/agendas/{agenda['id']}/items/{agenda['items'][0]['id']}/archive-to-records"
    before = sql("SELECT count(*) FROM repository_documents")
    with monkeypatch.context() as patch:
        take_away(patch, "records")
        res = admin_client.post(url, json={"category": "Contract"})
    assert (res.status_code, res.json()["detail"]) == (404, 'Module "records" is disabled')
    assert sql("SELECT count(*) FROM repository_documents") == before
    sql("UPDATE core_modules SET enabled = TRUE WHERE module_id = 'records'")
    assert ok(admin_client.post(url, json={"category": "Contract"}), 201)["category"] == "Contract"


@pytest.mark.parametrize(("item_number", "typed", "saved"), [("", " R-7 ", "R-7"), ("2027-04", "", "2027-04"), ("2027-04", "R-7", "R-7"), ("", " ", None)])
def test_an_archived_item_keeps_its_number_or_gets_the_next_one(admin_client, item_number, typed, saved):
    agenda = make_agenda(admin_client, "Paving contract")
    item = agenda["items"][0]["id"]
    sql("UPDATE agenda_items SET ordinance_number = %s WHERE id = %s", item_number, item)
    made = ok(admin_client.post(f"/api/agendas/{agenda['id']}/items/{item}/archive-to-records", json={"doc_number": typed}), 201)
    number, = sql("SELECT doc_number FROM repository_documents WHERE id = %s", made["record_id"])
    assert made["doc_number"] == number
    assert number == saved if saved else re.fullmatch(rf"REC-\d{{4}}-{made['record_id']:04d}", number)
