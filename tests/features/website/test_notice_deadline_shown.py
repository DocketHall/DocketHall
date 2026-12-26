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

"""The public list says when the deadline of a bid or job has passed."""

from tests.support.payments import days_ago, ok


def test_a_passed_deadline_is_marked(admin_client, anon_client):
    made = {
        label: ok(admin_client.post("/api/notices", json={
            "title": f"Deadline {label}", "category": "bid", "is_published": True, "deadline_at": deadline}), 201)["id"]
        for label, deadline in (("past", days_ago(2)), ("today", days_ago(0)), ("none", ""))
    }
    listed = {n["id"]: n["deadline_passed"] for n in ok(anon_client.get("/api/notices/public?q=Deadline"))}
    assert [listed[made[k]] for k in ("past", "today", "none")] == [True, False, False]
