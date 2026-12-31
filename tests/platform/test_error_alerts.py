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

"""Alerts about server errors, and the number that ties an error to its request."""

import re

import pytest

from tests.support.integrations import open_network, web_server  # noqa: F401


@pytest.mark.parametrize("moved", [False, True])
def test_an_alert_goes_only_to_the_address_that_was_set(web_server, open_network, monkeypatch, moved):  # noqa: F811
    from app.monitoring import observability

    web_server.moved_to = f"{web_server.address}/elsewhere" if moved else ""
    monkeypatch.setenv("ERROR_ALERT_WEBHOOK_URL", f"{web_server.address}/alert")
    monkeypatch.setattr(observability, "_LAST_ALERT_AT", {})
    monkeypatch.setattr(observability._ALERT_EXECUTOR, "submit", lambda job: job())
    observability.send_error_alert("RuntimeError", "/api/x")
    assert web_server.paths() == ["/alert"]


@pytest.mark.parametrize("sent", ["two words", "<script>", "a" * 65])
def test_an_unsafe_request_number_is_replaced(anon_client, sent):
    assert re.fullmatch("[0-9a-f]{12}", anon_client.get("/api/health", headers={"X-Request-ID": sent}).headers["x-request-id"])
    assert anon_client.get("/api/health", headers={"X-Request-ID": "req-1"}).headers["x-request-id"] == "req-1"
