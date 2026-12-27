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
"""A proposal may ask for any upcoming open meeting of a body that takes proposals. Agenda Preferences says which do."""

from datetime import timedelta

import pytest

from app.civic_time import city_today
from app.db import pool
from app.modules.agendas.migrations import MIGRATIONS
from tests.support.agendas import get_agenda
from tests.support.payments import ok, sql

PREFS, PROPOSALS = "/api/agendas/preferences", "/api/agendas/council/submissions"


@pytest.fixture
def meeting(admin_client):
    def make(body, days=30):
        with pool.connection() as conn:
            day = city_today(conn) + timedelta(days=days)
        return ok(admin_client.post("/api/agendas", json={"title": f"{body} meeting", "body": body, "meeting_date": day.isoformat()}), 201)["id"]
    return make


def settings(client, **changes):
    saved = ok(client.put(PREFS, json=changes))
    assert ok(client.get(PREFS))["proposal_bodies"] == saved["proposal_bodies"]
    return saved["proposal_bodies"]


def targets(client):
    return {t["id"]: t["body"] for t in ok(client.get("/api/agendas/council/targets"))}


def propose(client, agenda_id):
    return client.post(PROPOSALS, json={"title": "Crosswalk", "target_agenda_id": agenda_id})


def test_only_bodies_that_were_chosen_take_proposals(admin_client, meeting):
    council, parks = meeting("City Council"), meeting("Parks Committee")
    assert ok(admin_client.get(PREFS))["proposal_bodies"] == ["City Council"]
    assert targets(admin_client) == {council: "City Council"}
    assert propose(admin_client, parks).status_code == 400

    assert settings(admin_client, proposal_bodies=["Parks Committee"]) == ["Parks Committee"]
    assert targets(admin_client) == {parks: "Parks Committee"}
    ok(propose(admin_client, parks), 201)
    assert propose(admin_client, council).status_code == 400


def test_a_meeting_that_is_over_takes_none(admin_client, meeting):
    over, today, undated = (meeting("City Council", days) for days in (-1, 0, 5))
    sql("UPDATE agendas SET meeting_date = NULL WHERE id = %s", undated)
    assert set(targets(admin_client)) == {today, undated}
    refused = propose(admin_client, over)
    assert (refused.status_code, refused.json()["detail"]) == (400, "Selected target agenda is not available")


def test_the_choice_follows_the_list_of_bodies(admin_client):
    settings(admin_client, bodies=["City Council", "Parks", "Planning"], proposal_bodies=["Parks", "City Council", "Nobody"])
    assert settings(admin_client, bodies=["City Council", "PARKS", "Planning", "Library"]) == ["City Council", "PARKS"]
    assert settings(admin_client, bodies=["Town Council", "Planning", "Library"]) == ["Town Council"], "a council with a new name"
    assert settings(admin_client, proposal_bodies=[]) == []
    assert settings(admin_client, bodies=["Town Council", "Planning", "Parks"]) == [], "one that was switched off stays off"


@pytest.mark.parametrize(("asked_for", "given"), [("Planning Commission", "Planning Commission"), (None, "Parks Committee")])
def test_a_new_meeting_is_of_the_body_that_was_asked_for(admin_client, meeting, asked_for, given):
    settings(admin_client, proposal_bodies=["Parks Committee", "Planning Commission"])
    meeting("City Council")
    proposal = ok(propose(admin_client, asked_for and meeting(asked_for)), 201)["id"]
    done = ok(admin_client.post(f"{PROPOSALS}/{proposal}/accept", json={"new_agenda_title": "Extra"}))
    assert get_agenda(admin_client, done["agenda_id"])["body"] == given


def test_a_new_meeting_has_a_body_when_none_takes_proposals(admin_client):
    settings(admin_client, bodies=["Planning", "Parks"], proposal_bodies=[])
    proposal = ok(propose(admin_client, None), 201)["id"]
    done = ok(admin_client.post(f"{PROPOSALS}/{proposal}/accept", json={"new_agenda_title": "Extra"}))
    assert get_agenda(admin_client, done["agenda_id"])["body"] == "Planning"


@pytest.mark.parametrize(("bodies", "taking"), [
    ('["Parks", "Youth COUNCIL", "City Council"]', ["Youth COUNCIL", "City Council"]), ('["Parks"]', []),
])
def test_an_existing_city_starts_with_its_councils(admin_client, bodies, taking):
    """Also after restoring a backup from before, which brings the bodies but not the choice."""
    settings(admin_client, bodies=["Parks"])
    sql("UPDATE agenda_preferences SET bodies = %s::jsonb", bodies)
    start, = (m for m in MIGRATIONS if m.name == "councils_take_proposals")
    assert start.repeat_on_restore
    with pool.connection() as conn:
        start.apply(conn)
    assert ok(admin_client.get(PREFS))["proposal_bodies"] == taking
