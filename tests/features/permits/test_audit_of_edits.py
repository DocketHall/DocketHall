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

"""The audit log says which stored permit fields changed, and every change of status."""
import pytest

from tests.support.payments import make_permit, ok, sql
from tests.support.permits import make_contractor


def summaries(action):
    row = sql("SELECT array_agg(summary ORDER BY id) FROM core_audit_log WHERE action = %s", action)
    return row[0] or []


def actors(action):
    row = sql("SELECT array_agg(actor_username ORDER BY id) FROM core_audit_log WHERE action = %s", action)
    return row[0] or []


def edit(client, permit, **body):
    return ok(client.patch(f"/api/permits/{permit['id']}", json=body))


@pytest.fixture
def permit(admin_client, applicant_client):
    return make_permit(admin_client, applicant_client, fee="")


@pytest.mark.parametrize("body, what", [
    ({"expires_at": "2099-05-01"}, "Expiration Date -> 2099-05-01"),
    ({"custom_data": {"fence_height": "6 feet"}}, "Custom Fields Updated (fence height)"),
    ({"planning_data": {"complete_date": "2030-01-02"}}, "Planning Data Updated (complete date)"),
])
def test_an_edit_is_recorded_once_and_only_when_it_changes_something(admin_client, permit, body, what):
    edit(admin_client, permit, **body)
    edit(admin_client, permit, **body)  # the same again changes nothing
    assert summaries("permit.updated") == [f"{permit['permit_number']}: {what}"]


def test_a_form_sent_back_with_nothing_filled_in_is_not_recorded(admin_client, permit):
    edit(admin_client, permit, expires_at="", custom_data={"notes": ""},
         planning_data={"complete_date": "", "extended_60_days": False, "abutting_owners": []})
    assert summaries("permit.updated") == []


def test_choosing_a_contractor_by_id_alone_is_recorded(admin_client, permit):
    contractor = make_contractor(admin_client)
    edit(admin_client, permit, contractor_id=contractor["id"])
    edit(admin_client, permit, contractor_id=contractor["id"])
    [entry] = summaries("permit.updated")
    assert entry.startswith(f"{permit['permit_number']}: Application Details Updated (contractor, ")
