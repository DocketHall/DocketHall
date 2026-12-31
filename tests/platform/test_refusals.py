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
"""A refused rule becomes one kind of answer (`app/answers/refused.py`)."""

import pytest
from app import refusals
from app.answers.refused import answer_refusals
from app.values.field_errors import field_error
from fastapi import FastAPI
from fastapi.testclient import TestClient


def _answer(refusal):
    app = FastAPI()
    answer_refusals(app)

    @app.get("/")
    def ask():
        raise refusal

    return TestClient(app).get("/")


@pytest.mark.parametrize(("kind", "status"), [
    (refusals.Refusal, 400), (refusals.NotSignedIn, 401), (refusals.NotAllowed, 403), (refusals.NotFound, 404),
    (refusals.Conflict, 409), (refusals.TooLarge, 413), (refusals.Unprocessable, 422), (refusals.TooMany, 429),
    (refusals.OutsideFailure, 502), (refusals.Busy, 503),
])
def test_each_kind_has_its_status_and_keeps_its_words(kind, status):
    answer = _answer(kind("No such permit"))
    assert (answer.status_code, answer.json()) == (status, {"detail": "No such permit"})


def test_a_refusal_can_say_when_to_come_back():
    assert _answer(refusals.Busy("Try later", headers={"Retry-After": "30"})).headers["retry-after"] == "30"


def test_a_refusal_marks_the_fields_of_a_form():
    answer = _answer(field_error("Already used", "name", status_code=409))
    assert answer.status_code == 409
    assert answer.json()["detail"][0]["loc"] == ["body", "name"]
