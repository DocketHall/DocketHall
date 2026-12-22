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


from tests.support.payments import ok, sql, uid


def test_an_item_whose_file_is_missing_is_not_archived(admin_client):
    agenda = ok(admin_client.post("/api/agendas", json={"title": "Council", "body": "City Council", "meeting_date": "2030-06-01"}), 201)["id"]
    item = ok(admin_client.post(f"/api/agendas/{agenda}/items", json={"title": "Paving"}), 201)["items"][0]["id"]
    sql("INSERT INTO agenda_documents (agenda_item_id, position, title, filename, content_type, size_bytes, sha256, object_key) "
        "VALUES (%s, 1, 'Contract', 'contract.pdf', 'application/pdf', 1, '', %s)",
        item, f"gone/{uid()}.pdf")
    before = sql("SELECT count(*) FROM repository_documents")
    res = admin_client.post(f"/api/agendas/{agenda}/items/{item}/archive-to-records", json={"category": "Contract"})
    assert res.status_code == 404
    assert sql("SELECT count(*) FROM repository_documents") == before
