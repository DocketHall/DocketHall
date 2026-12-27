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

"""Residents see how large a notice's file is before they open it."""
from tests.support.payments import ok
from tests.support.questions import agree


def _public(client, notice):
    return next(n for n in ok(client.get("/api/notices/public")) if n["id"] == notice)


def test_a_notice_gives_the_size_of_its_file(admin_client, api_client):
    notice = ok(agree(admin_client, "POST", "/api/notices", json={"title": "Sewer bid", "is_published": True}), 201)["id"]
    ok(admin_client.post(f"/api/notices/{notice}/attachment", files={"file": ("terms.txt", b"Bids are open.", "text/plain")}))
    assert _public(api_client, notice)["attachment_size_bytes"] == 14
    ok(agree(admin_client, "PATCH", f"/api/notices/{notice}", json={"attachment_url": "https://example.org/terms.pdf"}))
    assert _public(api_client, notice)["attachment_size_bytes"] == 0
