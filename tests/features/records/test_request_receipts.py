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

"""A resident who asks for records is emailed the number of the request."""

import pytest

from app.limits import rate_limit
from app.values.dates import in_words
from tests.support.mailbox import working_mail
from tests.support.payments import ok

URL = "/api/records/requests/public"


@pytest.fixture()
def mail(monkeypatch):
    return working_mail(monkeypatch)


def ask(client, email=""):
    return ok(client.post(URL, json={"subject": "Secret subject", "requester_email": email, "requester_name": "Pat"}), 201)


def test_the_requester_is_sent_the_number_and_nothing_they_typed(anon_client, mail):
    made = ask(anon_client, "pat@example.com")
    [(to, subject, text)] = mail()
    number = made["request_number"]
    assert (to, subject) == ("pat@example.com", f"[DocketHall] We received your public records request {number}")
    assert f"Its number is {number}, and a response is due by {in_words(made['due_date'])}." in text
    assert "Secret subject" not in text and "Pat," not in text and f"https://city.example/#records/{number}" in text


def test_a_request_without_an_address_sends_nothing(anon_client, mail):
    ask(anon_client)
    assert mail() == []


def test_one_address_is_not_flooded(anon_client, mail, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    rate_limit.rate_limiter.reset()
    for _ in range(4):
        ask(anon_client, "pat@example.com")
    rate_limit.rate_limiter.reset()
    assert len(mail()) == 3
