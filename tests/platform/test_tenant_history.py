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


"""Adding or changing a city on a shared server is kept in that city's audit log."""

from app.db.tenant_state import tenant_context
from tests.support.complaints import audits
from tests.support.payments import ok


def test_new_and_changed_cities_are_recorded(anon_client, monkeypatch):
    monkeypatch.setenv("PLATFORM_ADMIN_TOKEN", "token")
    key = {"X-Platform-Token": "token"}
    ok(anon_client.post("/api/platform/tenants", headers=key, json={"slug": "oakridge"}), 201)
    ok(anon_client.patch("/api/platform/tenants/oakridge", headers=key, json={"status": "suspended"}))
    assert audits("tenant") == []  # the first city's staff do not read about other cities
    with tenant_context("oakridge", "tenant_oakridge"):
        assert audits("tenant") == [("platform_admin", f"tenant.{what}", "tenant", "oakridge") for what in ("create", "update")]
