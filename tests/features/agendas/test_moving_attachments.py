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
"""Moving a file within an agenda item and to another item of the same agenda."""

import pytest

from tests.support.agendas import finalize, get_agenda, make_agenda
from tests.support.payments import ok


@pytest.fixture
def meeting(admin_client):
    """Item A has the files 1, 2 and 3; item B has 8 and 9."""
    agenda = make_agenda(admin_client, "A", "B")
    for item, names in zip(agenda["items"], ("123", "89"), strict=True):
        for name in names:
            ok(admin_client.post(f"/api/agendas/{agenda['id']}/items/{item['id']}/documents", data={"title": name},
                                 files={"file": (f"{name}.txt", name.encode(), "text/plain")}), 201)
    return get_agenda(admin_client, agenda["id"])


def files(client, meeting):
    """The titles under each item, in order. Their positions always count from 1."""
    items = get_agenda(client, meeting["id"])["items"]
    for item in items:
        assert [d["position"] for d in item["documents"]] == list(range(1, len(item["documents"]) + 1))
    return ["".join(d["title"] for d in item["documents"]) for item in items]


def move(client, meeting, file, *, item=0, **change):
    source = meeting["items"][item]
    return client.patch(f"/api/agendas/{meeting['id']}/items/{source['id']}/documents/{source['documents'][file]['id']}", json=change)


@pytest.mark.parametrize(("file", "position", "order"), [(2, 1, "312"), (0, 2, "213"), (0, 3, "231"), (0, 99, "231"), (1, 2, "123")])
def test_a_file_can_be_moved_within_its_item(admin_client, meeting, file, position, order):
    ok(move(admin_client, meeting, file, position=position))
    assert files(admin_client, meeting) == [order, "89"]


@pytest.mark.parametrize(("position", "order"), [(None, "892"), (1, "289"), (2, "829"), (99, "892")])
def test_a_file_can_be_moved_to_another_item(admin_client, meeting, position, order):
    change = {} if position is None else {"position": position}
    ok(move(admin_client, meeting, 1, target_item_id=meeting["items"][1]["id"], **change))
    assert files(admin_client, meeting) == ["13", order]
    moved = meeting["items"][0]["documents"][1]
    assert admin_client.get(f"/api/agendas/{meeting['id']}/documents/{moved['id']}/download").content == b"2"


def test_a_file_stays_when_it_cannot_go_there(admin_client, meeting):
    elsewhere = make_agenda(admin_client, "Z")["items"][0]["id"]
    for target in (elsewhere, 999999):
        assert move(admin_client, meeting, 0, target_item_id=target).status_code == 404
    finalize(admin_client, meeting["id"])
    assert move(admin_client, meeting, 0, position=3).status_code == 400
    assert files(admin_client, meeting) == ["123", "89"]
