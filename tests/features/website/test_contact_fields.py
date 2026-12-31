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

"""One rule for a person's phone number, one for a number the city publishes and one for an email address."""

import pytest
from pydantic import TypeAdapter, ValidationError

from app.values.bounded_types import Email, ListedPhone, Phone
from tests.support.payments import ok, sql

APOSTROPHE = "pat.o'example@example.com"


def accepted(kind, text):
    try:
        return TypeAdapter(kind).validate_python(text)
    except ValidationError:
        return None


@pytest.mark.parametrize("number", ["911", "555-FOR-HELP"])
def test_the_city_may_publish_a_number_that_a_person_may_not_give(number):
    assert accepted(ListedPhone, f" {number} ") == number
    assert accepted(Phone, number) is None


def test_a_listed_number_needs_three_digits():
    assert (accepted(ListedPhone, "abc 12"), accepted(ListedPhone, "311"), accepted(ListedPhone, " ")) == (None, "311", "")


def test_an_address_may_have_an_apostrophe_before_the_at_sign_only():
    assert accepted(Email, f" {APOSTROPHE} ") == APOSTROPHE
    assert accepted(Email, "pat@exam'ple.com") is None
    assert accepted(Email, "'pat@example.com'") is None


def blamed(res):
    assert res.status_code in (400, 422), res.text
    return [part["loc"][-1] for part in res.json()["detail"]]


def test_the_published_accessibility_contact_is_checked(admin_client):
    settings = "/api/pdf/settings"
    assert blamed(admin_client.put(settings, json={"contact_phone": "abc"})) == ["contact_phone"]
    assert blamed(admin_client.put(settings, json={"contact_email": "clerk at city"})) == ["contact_email"]
    ok(admin_client.put(settings, json={"contact_phone": "555-FOR-HELP", "contact_email": "clerk@example.gov"}))


@pytest.mark.parametrize("field", ["billing_phone", "water_emergency_phone", "sewer_emergency_phone"])
def test_the_numbers_on_utility_statements_are_checked(admin_client, field):
    settings = ok(admin_client.get("/api/utilities/settings"))
    assert blamed(admin_client.put("/api/utilities/settings", json={**settings, field: "ask us"})) == [field]


def test_the_alerts_sign_up_says_when_a_number_is_not_one(anon_client):
    sign_up = {"email": "pat@example.com", "topics": ["agendas"]}
    assert blamed(anon_client.post("/api/subscriptions/subscribe", json={**sign_up, "phone": "abc"})) == ["phone"]
    assert sql("SELECT count(*) FROM public_subscriptions")[0] == 0
    ok(anon_client.post("/api/subscriptions/subscribe", json={**sign_up, "phone": "(651) 555-0100"}))
    assert sql("SELECT phone FROM public_subscriptions")[0] == "6515550100"


def test_the_alerts_sign_up_needs_an_address(anon_client):
    assert blamed(anon_client.post("/api/subscriptions/subscribe", json={"email": " ", "topics": ["agendas"]})) == ["email"]


FOOTER = "/api/branding"


@pytest.mark.parametrize("line", ["Water | abc", "Water", "Water |", "| 651-555-0100", "Water 651-555-0100"])
def test_each_important_number_is_a_name_and_a_number_to_dial(admin_client, line):
    res = admin_client.put(FOOTER, json={"footer_important_numbers": f"Clerk | 651-555-0101\n\n{line}"})
    assert blamed(res) == ["footer_important_numbers"]
    assert "Line 3:" in res.json()["detail"][0]["msg"]


def test_important_numbers_with_blank_lines_and_short_numbers_are_kept(admin_client):
    text = "Clerk | 651-555-0101 ext 4\n\nNon-emergency | 311"
    ok(admin_client.put(FOOTER, json={"footer_important_numbers": text}))
    assert ok(admin_client.get(FOOTER))["footer_important_numbers"] == text


def test_an_apostrophe_in_an_address_is_escaped_on_the_pages_made_here(anon_client):
    """The confirmation page of the email alerts is the one page made on the server that repeats a typed address."""
    from datetime import UTC, datetime, timedelta

    from app.subscriptions import _hash_token

    row = sql("INSERT INTO public_subscriptions (email, topic, token) VALUES (%s, 'agendas', 't1') RETURNING id", APOSTROPHE)
    sql("INSERT INTO subscription_confirm_tokens (token_hash, subscription_id, expires_at) VALUES (%s, %s, %s) RETURNING token_hash",
        _hash_token("open-sesame"), row[0], datetime.now(UTC) + timedelta(hours=1))
    page = anon_client.get("/api/subscriptions/confirm?token=open-sesame").text
    assert "pat.o&#x27;example@example.com" in page
    assert APOSTROPHE not in page
