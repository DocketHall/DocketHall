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

"""Small pages the server builds from what people typed may load nothing and cannot be shown inside another site."""

import pytest


def rules(res):
    return {part.split()[0]: part.split()[1:] for part in res.headers["content-security-policy"].split(";")}


def test_a_link_preview(anon_client):
    res = anon_client.get("/api/public/share-card", params={"path": "/news"})
    assert res.status_code == 200
    assert rules(res) == {"default-src": ["'none'"], "frame-ancestors": ["'none'"]}


@pytest.mark.parametrize("path", ["/api/subscriptions/confirm", "/api/subscriptions/unsubscribe", "/api/calendar/reservations/public/confirm"])
def test_a_page_opened_from_an_email(anon_client, path):
    found = rules(anon_client.get(path, params={"token": "no-such-token"}))
    assert found == {"default-src": ["'none'"], "img-src": ["'self'"], "style-src": ["'unsafe-inline'"], "form-action": ["'self'"],
                     "base-uri": ["'none'"], "frame-ancestors": ["'none'"]}  # img-src is for the city's logo
