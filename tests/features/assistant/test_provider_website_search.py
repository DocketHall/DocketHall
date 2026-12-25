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

"""When the assistant may not search outside websites, it says why."""

import pytest

from app.ai_assistant.web_search import search_city_websites
from tests.support.assistant import ADMIN


@pytest.mark.parametrize("demo,error", [
    ("true", "External website search is disabled in Demo Mode."),
    ("false", "No external websites are configured."),
])
def test_a_search_that_cannot_be_made_says_why(api_client, monkeypatch, demo, error):
    monkeypatch.setenv("DEMO_MODE", demo)
    assert search_city_websites({"query": "parking"}, ADMIN) == ({"ok": False, "error": error}, None)
