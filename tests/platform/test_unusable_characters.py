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
import pytest

from tests.support.days import some_day_ahead

NUL = "a\x00b"


@pytest.mark.parametrize(("method", "path", "sent"), [
    ("POST", "/api/login", {"json": {"username": NUL, "password": "x"}}),
    ("GET", "/api/public/search", {"params": {"q": NUL}}),
    ("GET", "/api/blog/public/posts/a%00b", {}),
    ("POST", "/api/agendas", {"json": {"title": NUL, "body": "City Council", "meeting_date": some_day_ahead()}}),
    ("POST", "/api/forms", {"json": {"title": "Contact", "fields": [{"id": "a", "label": NUL, "type": "text"}]}}),  # stored as JSON
])
def test_text_the_database_cannot_hold_is_refused(admin_client, method, path, sent):
    res = admin_client.request(method, path, **sent)
    assert res.status_code == 400, res.text
    assert "character" in res.json()["detail"]
