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
"""Deciding on an as-built drawing."""

import pytest

from tests.support.payments import clerk, make_permit, meanwhile, ok, sql


def review(client, permit, action="approve"):
    return client.post(f"/api/permits/{permit['id']}/as-built/review", json={"action": action})


def test_the_reviewer_is_checked_against_a_permit_changed_at_the_same_moment(admin_client, applicant_client):
    permit, other = make_permit(admin_client, applicant_client), make_permit(admin_client, applicant_client)
    sql("UPDATE permit_types SET as_built_approver_role = 'clerk' WHERE id = %s", other["permit_type_id"])
    staff = clerk("permits.manage")
    sql("UPDATE users SET title = 'City Engineer' WHERE username = %s", ok(staff.get("/api/me"))["username"])
    res = meanwhile("UPDATE permits SET permit_type_id = %s WHERE id = %s", (other["permit_type_id"], permit["id"]),
                    lambda: review(staff, permit))
    assert res.status_code == 403, res.text


@pytest.mark.parametrize("action", ["approve", "request_revisions"])
def test_a_decision_that_is_undone_leaves_no_audit_entry(admin_client, applicant_client, monkeypatch, action):
    from app.modules.permits import routes

    permit = make_permit(admin_client, applicant_client)
    logged = "SELECT count(*) FROM core_audit_log WHERE action LIKE 'permits.as_built%%' AND target_id = %s"
    with monkeypatch.context() as patch:
        def fail(*_args):
            raise RuntimeError("the rest of the request failed")

        patch.setattr(routes, "resolve_applicant_email", fail)
        with pytest.raises(RuntimeError):
            review(admin_client, permit, action)
    assert sql(logged, str(permit["id"]))[0] == 0
    ok(review(admin_client, permit, action))
    assert sql(logged, str(permit["id"]))[0] == 1
