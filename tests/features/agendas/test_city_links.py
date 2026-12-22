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


"""Links the city gives in its settings are shown to everyone, so only plain web addresses are accepted."""

import pytest

FIELDS = ("alert_link_url", "city_website_url", "directory_url")
BAD = ["javascript:alert(1)", "//evil.example", "https:", "https:///x", "https://a.example\\@evil.example",
       "https://a.example/%5cx", "https://a.example/\n", "\thttps://a.example", "https://a.example/a b", "https://a.example/" + "a" * 500]


@pytest.mark.parametrize("field", FIELDS)
def test_a_link_must_be_a_plain_web_address(admin_client, field):
    answers = {url: admin_client.put("/api/agendas/preferences/general", json={field: url}).status_code for url in BAD}
    assert set(answers.values()) <= {400, 422}, answers
    saved = admin_client.put("/api/agendas/preferences/general", json={field: " https://city.example.com/a "})
    assert saved.status_code == 200, saved.text
    assert admin_client.get("/api/agendas/preferences").json()[field] == "https://city.example.com/a"
