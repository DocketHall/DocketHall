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

from datetime import timedelta

from app.values.civic_time import city_today
from tests.support.payments import ok
from tests.support.questions import agree


def test_a_passed_deadline_is_marked(admin_client, anon_client):
    made = {
        label: ok(agree(admin_client, "POST", "/api/notices", json={
            "title": f"Deadline {label}", "category": "bid", "is_published": True, "deadline_at": deadline}), 201)["id"]
        # The city's own date: a deadline of today has not passed, whatever date the server's clock shows.
        for label, deadline in (("past", str(city_today() - timedelta(days=2))), ("today", str(city_today())), ("none", ""))
    }
    listed = {n["id"]: n["deadline_passed"] for n in ok(anon_client.get("/api/notices/public?q=Deadline"))}
    assert [listed[made[k]] for k in ("past", "today", "none")] == [True, False, False]
