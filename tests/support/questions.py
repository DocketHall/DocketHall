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

"""Answer the server's questions as the web app does (`app/saving/ask_first.py`)."""

import json
from urllib.parse import quote


def yes(asked: dict, reason: str = "") -> dict[str, str]:
    """The headers that answer one question with yes, exactly as it was asked."""
    return {"X-Confirmed": quote(json.dumps({asked["key"]: {"seen": asked["seen"], "reason": reason}}))}


def agree(client, method: str, url: str, *, reason: str = "", **request):
    """Send, answer every question with yes (and `reason`), and return the last response."""
    answers: dict[str, dict[str, str]] = {}
    headers = request.pop("headers", {})
    res = client.request(method, url, headers=headers, **request)
    while res.status_code == 409 and (question := res.json().get("question")):
        assert question["key"] not in answers, f"asked again although answered: {res.text}"
        answers[question["key"]] = {"seen": question["seen"], "reason": reason}
        res = client.request(method, url, headers={**headers, "X-Confirmed": quote(json.dumps(answers))}, **request)
    return res


def question(res) -> dict:
    """What the server asks before it goes on."""
    assert res.status_code == 409 and "question" in res.json(), res.text
    return res.json()["question"]
