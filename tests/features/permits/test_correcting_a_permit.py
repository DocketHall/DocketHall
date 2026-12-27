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
"""Staff take back what was put on a permit: workflow steps, inspections and outdated files."""

import pytest

from tests.support.payments import make_permit, ok
from tests.support.permits import attach, catch_mail
from tests.support.questions import agree

ADDED = {"workflow": ({"step_name": "Plan check"}, "workflow_steps", "step_name"),
         "inspections": ({"inspection_type": "Framing"}, "inspections", "inspection_type")}


@pytest.fixture()
def permit(admin_client, applicant_client):
    return make_permit(admin_client, applicant_client)


@pytest.mark.parametrize("kind", ADDED)
def test_a_step_or_inspection_can_be_removed_from_its_own_permit_only(admin_client, applicant_client, permit, kind):
    body, listed, name = ADDED[kind]
    url = f"/api/permits/{permit['id']}/{kind}"
    entry = next(e for e in ok(admin_client.post(url, json=body), 201)[listed] if e[name] == body[name])
    other = make_permit(admin_client, applicant_client)

    def ids():
        return [e["id"] for e in ok(admin_client.get(f"/api/permits/{permit['id']}"))[listed]]

    before = ids()
    ok(agree(admin_client, "DELETE", f"/api/permits/{other['id']}/{kind}/{entry['id']}"))
    assert ids() == before
    after = [e["id"] for e in ok(agree(admin_client, "DELETE", f"{url}/{entry['id']}"))[listed]]
    assert after == ids() == [i for i in before if i != entry["id"]]


def test_a_file_can_be_marked_outdated_and_put_back(admin_client, applicant_client, permit, monkeypatch):
    sent = catch_mail(monkeypatch)
    file = ok(attach(admin_client, permit), 201)["documents"][0]["id"]
    url = f"/api/permits/{permit['id']}/documents/{file}/supersede"
    for outdated, said in ((True, "Marked Superseded"), (False, "Restored from Superseded")):
        assert ok(admin_client.patch(url))["documents"][0]["is_superseded"] is outdated
        assert ok(applicant_client.get(f"/api/permits/{permit['id']}"))["documents"][0]["is_superseded"] is outdated
        assert said in sent[-1][1]
    other = make_permit(admin_client, applicant_client)
    assert admin_client.patch(f"/api/permits/{other['id']}/documents/{file}/supersede").status_code == 404
