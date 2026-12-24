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


"""Signing up does not tell a stranger who is already enrolled in a program."""

import re

import pytest
from app.modules.reservations import program_mail
from tests.support.payments import ok, sql
from tests.support.permits import sign_up

CHILD = {"participant_name": "Kid Smith", "contact_email": "mom@example.com"}


@pytest.fixture()
def camp(admin_client, monkeypatch):
    """The sign-up address of a free program, and the mail it sends."""
    mail = []
    monkeypatch.setattr(program_mail, "send_direct_email", lambda *_a, **kw: mail.append(kw) or 1)
    made = ok(admin_client.post("/api/calendar/programs", json={"title": "Camp", "start_date": "2099-06-01", "capacity": 5}), 201)
    return f"/api/calendar/programs/{made['id']}/register", mail


def shape(res):
    return res.status_code, sorted(res.json()), res.json()["status"]


def test_a_second_sign_up_is_answered_like_the_first(camp, anon_client):
    url, mail = camp
    first, second = anon_client.post(url, json=CHILD), anon_client.post(url, json=CHILD)
    assert shape(first) == shape(second)
    assert "already has a registration" not in str(mail[0]) and "already has a registration" in str(mail[1])


def test_the_emailed_link_does_not_keep_a_second_spot(camp, anon_client):
    url, mail = camp
    for _ in range(2):
        ok(anon_client.post(url, json=CHILD), 201)
    first, second = (re.search(r"confirm[_a-z]*=([\w-]+)", str(m)).group(1) for m in mail)
    assert anon_client.post(url, json={"confirm_token": first}).status_code < 300
    assert anon_client.post(url, json={"confirm_token": second}).status_code == 409
    assert sql("SELECT count(*) FROM program_registrations WHERE confirmed_at IS NOT NULL")[0] == 1


def test_the_owner_of_the_address_is_told_plainly(camp, api_app):
    url, _ = camp
    parent = sign_up(api_app)
    child = {**CHILD, "contact_email": parent.user["email"]}
    ok(parent.post(url, json=child), 201)
    res = parent.post(url, json=child)
    assert res.status_code == 409 and "already registered" in res.json()["detail"]
