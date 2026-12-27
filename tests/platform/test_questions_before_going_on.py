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

"""The server's question before it goes on (`app/ask_first.py`)."""

import json
from urllib.parse import quote

import pytest
from app import ask_first
from fastapi import FastAPI
from fastapi.testclient import TestClient
from tests.support.questions import agree


@pytest.fixture()
def asking(api_app):
    """A small app that asks as the real one does. `facts` can change between two requests."""
    app = FastAPI()
    app.add_middleware(ask_first.AnswersMiddleware)
    app.add_exception_handler(ask_first.AskFirst, api_app.exception_handlers[ask_first.AskFirst])
    app.state.people = 5

    @app.post("/email")
    def email():
        ask_first.ask_first("email", "Publish?", because=f"This emails {app.state.people} people.", button="Publish")
        return {"sent": app.state.people}

    @app.post("/issue")
    def issue():
        because = ["A fee is unpaid.", "", "A step is open."]
        return {"why": ask_first.ask_first("issue", "Issue anyway?", because=because, button="Issue", danger=True, reason="Reason")}

    return TestClient(app)


def _answer(question, reason=""):
    return {"X-Confirmed": quote(json.dumps({question["key"]: {"seen": question["seen"], "reason": reason}}))}


def test_the_question_says_what_will_happen(asking):
    refused = asking.post("/issue")
    assert refused.status_code == 409
    question = refused.json()["question"]
    seen = question.pop("seen")
    assert seen and question == {
        "key": "issue", "title": "Issue anyway?", "because": ["A fee is unpaid.", "A step is open."], "button": "Issue",
        "danger": True, "reason": "Reason", "min_reason": 8, "max_reason": 500,
    }
    assert refused.json()["detail"] == "Issue anyway? A fee is unpaid. A step is open."


def test_a_yes_goes_on_and_counts_for_one_request_only(asking):
    assert agree(asking, "POST", "/email").json() == {"sent": 5}
    assert asking.post("/email").status_code == 409


def test_an_answer_does_not_count_once_the_facts_have_changed(asking):
    agreed = _answer(asking.post("/email").json()["question"])
    asking.app.state.people = 50
    again = asking.post("/email", headers=agreed)
    assert again.status_code == 409 and "50 people" in again.json()["detail"]


@pytest.mark.parametrize(("reason", "status"), [("", 409), ("       x       ", 409), ("1234567", 409), ("12345678", 200), ("x" * 500, 200), ("x" * 501, 409)])
def test_a_reason_must_say_something(asking, reason, status):
    question = asking.post("/issue").json()["question"]
    assert asking.post("/issue", headers=_answer(question, reason)).status_code == status


def test_the_reason_is_kept_as_written(asking):
    assert agree(asking, "POST", "/issue", reason="  Café owner’s emergency ").json() == {"why": "Café owner’s emergency"}


@pytest.mark.parametrize("header", ["", "{", "[]", "%7B", '"x"', '{"email": 1}', '{"email": {"seen": 1}}', "null"])
def test_anything_malformed_is_no_answer(asking, header):
    assert asking.post("/email", headers={"X-Confirmed": header}).status_code == 409


def test_too_many_answers_are_not_read():
    assert len(ask_first.read_answers(json.dumps({str(n): {} for n in range(10)}))) == 10
    assert ask_first.read_answers(json.dumps({str(n): {} for n in range(11)})) == {}
