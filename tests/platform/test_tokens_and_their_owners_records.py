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

"""Real records of the person whose token it is: the token reaches them by a permission, and never because they are its owner's."""

import re

import pytest

from tests.platform.test_other_peoples_records import NOT_RECORDS, NUMBERS, ONLY_CLOSED, City, _all_features_open, _listed, _requests  # noqa: F401
from tests.platform.test_route_access import MARKS, WHO, _all_permissions
from tests.support.accounts import token_browser
from tests.support.one_of_each import publish, requests_that_say_enough
from tests.support.platform import browser, operations
from tests.support.platform import outside_calls_blocked  # noqa: F401

# A second request hears something else than the first, whoever sends them. test_tokens_are_not_their_owner.py tries the first two.
NOT_TWICE = {
    "POST /api/gallery/public/photos/{photo_id}/like", "POST /api/agendas/public/{agenda_id}/speakers",
    "DELETE /api/calendar/spots/public/orders/{order_number}",
}
# The permission to manage permits opens everybody's, so the list of one's own shows nothing more. The other says whose token it is.
MAY_DIFFER = {"GET /api/permits/mine", "GET /api/me"}
# The keys that somebody gets for what they sent in, and the time of day
CHANGING = re.compile(r'"\w+_token":"[^"]+"|\d\d:\d\d:\d\d')
# Checking a PDF takes seconds, and says nothing about who asks.
CHECKS_A_PDF = re.compile(r"^/api/pdf/audit|/(accessibility|compliance)$")


@pytest.fixture()
def city(api_client, monkeypatch, outside_calls_blocked):  # noqa: F811
    monkeypatch.setenv("APP_BASE_URL", "https://city.example.com")
    made = City("default", "public", 50_000)
    publish()
    return made


def _asked(api_app, made, chosen):
    """The requests of these routes, about the records where they name one: (route, a way to send it)."""
    bodies = requests_that_say_enough(made)
    ops = [op for op in operations(api_app, "GET", "POST", "PUT", "PATCH", "DELETE") if op.name not in NOT_RECORDS | ONLY_CLOSED and chosen(op)]
    for op in ops:
        if not op.names:
            yield op.name, lambda client, op=op: op.send(client, **bodies.get(op.name, {}))
    for request in _requests([op for op in ops if op.names], made):
        yield request.op.name, lambda client, request=request: request.op.send(client, **request.said)


def _answer(send, client):
    try:
        res = send(client)
    except Exception as exc:  # the test client passes on what a visitor would see as a server error
        return 500, repr(exc)[:200]
    if res.headers.get("content-type") == "application/pdf":  # holds the moment it was made
        return res.status_code, "a PDF"
    return res.status_code, NUMBERS.sub("#", CHANGING.sub("", res.text))


def _heard_differently(asked, one, other):
    """Each route that answers these two differently, with what it says."""
    return {name: answers for name, send in asked if (answers := (_answer(send, one), _answer(send, other)))[0] != answers[1]}


def test_a_token_hears_what_a_visitor_hears(api_app, city):
    asked = list(_asked(api_app, city.made, lambda op: WHO.get(op.name) == "everyone" and op.name not in NOT_TWICE))
    for person in (city.owner, city.admin):
        different = _heard_differently(asked, token_browser(person.user), browser())
        assert not different, f"Ask in_person() before giving anything because of who somebody is:{_listed(different)}"
    assert _heard_differently(asked, city.owner, browser()).keys() >= {
        "GET /api/payments/public/bills/{reference_number}/receipt.pdf", "GET /api/complaints/documents/{doc_id}/download",
    }, "The owner no longer hears more than a visitor, so this proves nothing"


def test_two_tokens_with_the_same_permissions_hear_the_same(api_app, city):
    """They have every permission but those to send in and follow one's own."""
    permissions = {p for p in _all_permissions() if not p.endswith(".submit")}
    asked = list(_asked(api_app, city.made, lambda op: (
        op.method == "GET" and "+token" in MARKS.get(op.name, ()) and not CHECKS_A_PDF.search(op.template))))
    for person, role in ((city.owner, "applicant"), (city.member, "council_member")):
        stranger = token_browser(city.person(role).user, *permissions)
        different = _heard_differently(asked, token_browser(person.user, *permissions), stranger)
        assert different.keys() <= MAY_DIFFER, _listed({name: what for name, what in different.items() if name not in MAY_DIFFER})
        if person is city.owner:
            assert different.keys() == MAY_DIFFER, "The owner's own permit is no longer there, so this proves nothing"
