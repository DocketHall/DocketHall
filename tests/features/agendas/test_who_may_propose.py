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


"""Proposing an agenda item is its own permission; reading finalized agendas does not give it."""

import pytest

from tests.support.agendas import finalize, make_agenda
from tests.support.complaints import staff
from tests.support.payments import ok, sql

URL = "/api/agendas/council/submissions"


@pytest.fixture()
def finished(admin_client):
    agenda = make_agenda(admin_client, "Paving")
    finalize(admin_client, agenda["id"])
    return agenda["id"]


def reads(client, agenda):
    return [client.get(url).status_code for url in (
        "/api/agendas/council", f"/api/agendas/{agenda}/packet.pdf", f"/api/agendas/{agenda}/minutes.pdf")]


def proposes(client):
    return client.post(URL, json={"title": "Crosswalk"}).status_code


def test_non_administrative_staff_read_finalized_agendas_but_do_not_propose(api_app, finished):
    worker = staff(api_app)
    assert reads(worker, finished) == [200, 200, 200]
    assert proposes(worker) == 403
    assert worker.get(URL).status_code == 403


def test_the_permission_lets_them_propose(api_app):
    assert proposes(staff(api_app, "agendas.submit")) == 201


def test_council_members_propose_without_a_grant(api_app):
    assert proposes(staff(api_app, role="council_member")) == 201


def test_a_member_has_at_most_25_proposals_waiting(api_app, admin_client):
    member, another = (staff(api_app, role="council_member") for _ in range(2))
    sql("INSERT INTO council_submissions (submitted_by, title) SELECT u.id, 'Bench' FROM users u, generate_series(1, 24) WHERE u.username = %s",
        ok(member.get("/api/me"))["username"])
    assert [proposes(member), proposes(member), proposes(another)] == [201, 429, 201]
    decided = ok(member.get(URL))[0]["id"]
    ok(admin_client.post(f"{URL}/{decided}/decline", json={"review_note": "No"}))
    assert [proposes(member), proposes(member)] == [201, 429]


def test_whoever_may_propose_may_read_what_is_final(api_app, finished):
    assert reads(staff(api_app, "agendas.submit", role="applicant"), finished) == [200, 200, 200]


def test_a_resident_neither_reads_in_the_workspace_nor_proposes(api_app, finished):
    resident = staff(api_app, role="applicant")
    assert reads(resident, finished) == [403, 403, 403]
    assert proposes(resident) == 403


def test_viewing_does_not_open_a_draft(api_app, admin_client):
    draft = make_agenda(admin_client, "Paving")["id"]
    assert staff(api_app).get(f"/api/agendas/{draft}/packet.pdf").status_code == 403


def test_the_menu_offers_only_what_the_account_may_do(api_app):
    worker = staff(api_app)
    mine = set(ok(worker.get("/api/me"))["permissions"])
    modules = ok(worker.get("/api/modules"))["modules"]
    items = [i for m in modules if m["id"] == "agendas" for g in m["nav_groups"] for i in g["items"]]
    assert [i["section"] for i in items if i["permission"] in mine] == ["finalized-agendas", "decisions"]
