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


"""The public list of records is sent in pages of limited size."""

from tests.support.payments import ok, sql


def test_the_public_list_comes_in_pages(anon_client):
    sql("INSERT INTO repository_documents (doc_number, title, is_public) SELECT 'R-' || n, 'Lease ' || n, TRUE FROM generate_series(1, 501) n")

    def titles(**params):
        return [r["title"] for r in ok(anon_client.get("/api/records/public", params=params))]

    assert titles(limit=2, offset=1) == ["Lease 500", "Lease 499"]
    assert len(titles(limit=9999)) == 500
    assert len(titles(limit=0)) == 1
    assert titles(limit=1, offset=-5) == ["Lease 501"]
