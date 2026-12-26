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
"""Bills for licenses, registrations and inspections that are up for renewal."""

"""What the assistant changes on a contractor license."""

import pytest
from fastapi import HTTPException

from tests.support.assistant import ADMIN, act
from tests.support.modules import leave_out
from tests.support.payments import sql
from tests.support.permits import make_contractor

TOOL = "update_contractor_license"


def test_a_change_with_nothing_to_change_is_answered_without_an_action(admin_client):
    assert act(TOOL, {"contractor_id": 1}, ADMIN) == ({"ok": False, "error": "No fields provided"}, None)


@pytest.mark.parametrize("by", ["contractor_id", "license_number"])
def test_one_field_can_be_changed_by_id_or_license_number(admin_client, by):
    contractor = make_contractor(admin_client)
    make_contractor(admin_client)
    key = contractor["id"] if by == "contractor_id" else contractor["license_number"]
    answer, _ = act(TOOL, {by: key, "phone": "555-0111"}, ADMIN)
    assert (answer["ok"], answer["contractor_id"], answer["status"]) == (True, contractor["id"], "active")
    assert sql("SELECT array_agg(phone ORDER BY id) FROM contractor_licenses")[0] == ["555-0111", ""]


def test_an_expired_license_is_not_approved(admin_client):
    contractor = make_contractor(admin_client, status="pending")
    sql("UPDATE contractor_licenses SET license_expires_at = '2020-01-01' WHERE id = %s", contractor["id"])
    answer, action = act(TOOL, {"contractor_id": contractor["id"], "status": "active"}, ADMIN)
    assert (answer["ok"], action) == (False, None) and "expired on January 1, 2020" in answer["error"]
    assert sql("SELECT status FROM contractor_licenses WHERE id = %s", contractor["id"]) == ("pending",)


def test_without_the_permits_module_the_tool_says_what_is_missing(monkeypatch):
    from app.modules.licensing import handlers

    leave_out(monkeypatch, "permits")
    with pytest.raises(HTTPException) as refused:
        handlers.update_contractor_license_tool({"contractor_id": 1, "phone": "555-0100"}, ADMIN)
    assert (refused.value.status_code, refused.value.detail) == (
        404, "Contractors and compliance programs need the permits module")
