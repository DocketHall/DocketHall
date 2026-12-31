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


"""One address can only sign up to speak, or read the list, so often."""

import pytest


@pytest.mark.parametrize(("method", "allowed"), [("POST", 20), ("GET", 60)])
def test_speaker_requests_are_limited(anon_client, monkeypatch, method, allowed):
    from app.limits.rate_limit import rate_limiter

    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    rate_limiter.reset()
    try:
        codes = [anon_client.request(method, "/api/agendas/public/999999/speakers", json={}).status_code for _ in range(allowed + 1)]
    finally:
        rate_limiter.reset()
    assert 429 not in codes[:-1]
    assert codes[-1] == 429


def test_a_person_signs_up_once_for_an_item(admin_client, anon_client):
    from tests.support.agendas import COMING, finalize, make_agenda

    agenda = make_agenda(admin_client, "Paving", "Parks", meeting_date=COMING)
    paving, parks = (item["id"] for item in agenda["items"])
    finalize(admin_client, agenda["id"])
    url = f"/api/agendas/public/{agenda['id']}/speakers"

    def sign_up(item=paving, name="Pat Doe", **contact):
        return anon_client.post(url, json={"speaker_name": name, "agenda_item_id": item, **contact}).status_code

    assert sign_up(email="pat@example.com") == 201
    assert sign_up(name="pat DOE", email="PAT@example.com") == 409
    assert sign_up(phone="555-0100") == 201  # a namesake with another way to be reached
    assert sign_up(phone="555-0100") == 409
    assert sign_up(email="other@example.com") == 201
    assert sign_up(name="Sam Roe", email="pat@example.com") == 201
    assert sign_up(item=parks, email="pat@example.com") == 201
    assert sign_up(item=None, email="pat@example.com") == 201
    assert sign_up(item=None, email="pat@example.com") == 409
