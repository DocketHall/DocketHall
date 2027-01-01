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

"""Answers to public forms: how much is accepted, and how much mail one form or address can cause."""

import pytest

from tests.support.payments import ok
from tests.support.questions import agree


@pytest.fixture()
def mail(monkeypatch):
    """The messages sent to people: [(addresses, subject, body)]."""
    sent = []
    monkeypatch.setattr("app.messages.mail.send_direct_email", lambda to, subject, body, **_: sent.append((to, subject, body)))
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    from app.limits import rate_limit

    rate_limit.rate_limiter.reset()
    yield sent
    rate_limit.rate_limiter.reset()


def make_form(admin, **over):
    form = ok(agree(admin, "POST", "/api/forms", json={"title": "Survey", "fields": [{"key": "note", "label": "Note"}], **over}), 201)
    return f"/api/forms/public/{form['id']}/submit", form["id"]


def test_a_form_takes_at_most_a_hundred_answers(admin_client, anon_client):
    url, _ = make_form(admin_client)
    ok(anon_client.post(url, json={"responses": {f"q{n}": "x" for n in range(100)}}), 201)
    assert anon_client.post(url, json={"responses": {f"q{n}": "x" for n in range(101)}}).status_code in (400, 422)


def test_a_form_takes_at_most_64_kilobytes(admin_client, anon_client):
    url, _ = make_form(admin_client)
    ok(anon_client.post(url, json={"responses": {"note": "x" * 60_000}}), 201)
    assert anon_client.post(url, json={"responses": {"note": "x" * 66_000}}).status_code == 413


def test_the_confirmation_does_not_repeat_what_the_sender_typed(admin_client, anon_client, mail):
    """Anyone can enter someone else's address, so the city must not pass on their words."""
    url, _ = make_form(admin_client)
    ok(anon_client.post(url, json={"submitter_name": "Buy at evil.example", "submitter_email": "pat@example.com",
                                   "responses": {"note": "Visit evil.example"}}), 201)
    [(to, subject, body)] = mail
    assert to == ["pat@example.com"]
    assert "evil.example" not in subject + body


def test_one_address_gets_three_confirmations_an_hour(admin_client, anon_client, mail):
    url, _ = make_form(admin_client)
    for address in ["pat@example.com"] * 4 + ["sam@example.com"]:
        ok(anon_client.post(url, json={"submitter_email": address, "responses": {"note": "Hi"}}), 201)
    assert [to for to, _, _ in mail] == [["pat@example.com"]] * 3 + [["sam@example.com"]]


def test_a_form_forwards_ten_answers_in_five_minutes(admin_client, anon_client, mail):
    from app.limits.rate_limit import check_form_forward_email_rate_limit

    url, number = make_form(admin_client, forward_emails="clerk@example.com")
    other, _ = make_form(admin_client, forward_emails="other@example.com")
    for _ in range(9):
        assert check_form_forward_email_rate_limit(number)
    for address in (url, url, other):
        ok(anon_client.post(address, json={"responses": {"note": "Hi"}}), 201)
    assert [to for to, _, _ in mail] == [["clerk@example.com"], ["other@example.com"]]
