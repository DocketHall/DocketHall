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

"""Council members appear under their names, not the names they sign in with."""

import json

import pytest

from tests.support.agendas import HELD, finalize, get_agenda, make_agenda, patch_agenda
from tests.support.complaints import staff
from tests.support.payments import ok, sql

URL = "/api/agendas/council/submissions"


@pytest.fixture()
def member(api_app):
    """A council member called Ana Ruiz. `sign_in_name` is what they sign in with."""
    client = staff(api_app, "agendas.submit", role="council_member")
    client.sign_in_name = sql("UPDATE users SET first_name = 'Ana', last_name = 'Ruiz' WHERE role = 'council_member' RETURNING username")[0]
    return client


def _unnamed():
    sql("UPDATE users SET first_name = '', last_name = '' WHERE role = 'council_member'")


def _propose_and_accept(admin, member):
    proposal = ok(member.post(URL, json={"title": "Crosswalk"}), 201)["id"]
    agenda = make_agenda(admin)["id"]
    ok(admin.post(f"{URL}/{proposal}/accept", json={"agenda_id": agenda}))
    return agenda


def _record_sign_in_name(agenda, name):
    """What the app saved before it used people's names."""
    votes = json.dumps([{"member": name, "vote": "aye"}, {"member": "Pat Lee", "vote": "nay"}])
    sql("UPDATE agenda_items SET presenter = %s, minutes_motion_by = %s, minutes_second_by = 'Pat Lee', "
        "minutes_roll_call = %s::jsonb WHERE agenda_id = %s", name, name, votes, agenda)


def test_an_accepted_proposal_is_presented_by_name(admin_client, member):
    assert get_agenda(admin_client, _propose_and_accept(admin_client, member))["items"][0]["presenter"] == "Ana Ruiz"
    _unnamed()
    assert get_agenda(admin_client, _propose_and_accept(admin_client, member))["items"][0]["presenter"] == ""


def test_the_roll_call_lists_members_by_name(admin_client, member):
    agenda = make_agenda(admin_client, "Budget")["id"]
    _record_sign_in_name(agenda, member.sign_in_name)
    members = "/api/agendas/council-members"
    assert ok(admin_client.get(members))["members"] == ["Ana Ruiz", "Pat Lee"]
    _unnamed()  # The clerk still has to tell members apart.
    assert ok(admin_client.get(members))["members"] == [member.sign_in_name, "Pat Lee"]


@pytest.mark.parametrize(("named", "presenter", "voter"), [(True, "Ana Ruiz", "Ana Ruiz"), (False, "", "Council Member")])
def test_earlier_sign_in_names_are_not_shown_to_the_public(admin_client, anon_client, member, named, presenter, voter):
    agenda = make_agenda(admin_client, "Budget")["id"]
    _record_sign_in_name(agenda, member.sign_in_name)
    if not named:
        _unnamed()
    finalize(admin_client, agenda)
    patch_agenda(admin_client, agenda, meeting_date=HELD, minutes_status="approved")

    page, board = (anon_client.get(f"/api/agendas/public/{agenda}{path}") for path in ("", "/live-board"))
    assert ok(page)["items"][0]["presenter"] == presenter
    item = ok(board)["active_item"]
    assert (item["minutes_motion_by"], item["minutes_second_by"]) == (voter, "Pat Lee")
    assert [vote["member"] for vote in item["minutes_roll_call"]] == [voter, "Pat Lee"]
    assert member.sign_in_name not in page.text + board.text


@pytest.mark.parametrize("path", ["packet.pdf", "minutes.pdf"])
def test_earlier_sign_in_names_are_not_printed(admin_client, anon_client, member, path):
    import fitz

    agenda = make_agenda(admin_client, "Budget")["id"]
    _record_sign_in_name(agenda, member.sign_in_name)
    finalize(admin_client, agenda)
    patch_agenda(admin_client, agenda, meeting_date=HELD, minutes_status="approved")
    res = anon_client.get(f"/api/agendas/public/{agenda}/{path}")
    assert res.status_code == 200, res.text
    with fitz.open(stream=res.content, filetype="pdf") as doc:
        text = " ".join(" ".join(page.get_text() for page in doc).split())
    assert "Ana Ruiz" in text
    assert member.sign_in_name not in text


def test_a_title_that_staff_typed_stays(admin_client, anon_client):
    agenda = make_agenda(admin_client, "Budget")["id"]
    sql("UPDATE agenda_items SET presenter = 'Mayor' WHERE agenda_id = %s", agenda)
    finalize(admin_client, agenda)
    assert ok(anon_client.get(f"/api/agendas/public/{agenda}"))["items"][0]["presenter"] == "Mayor"


def test_an_upgrade_puts_names_in_agendas_whose_minutes_are_open(admin_client, member):
    from app.db import pool
    from app.modules.agendas.migrations import MIGRATIONS

    open_minutes, approved = (make_agenda(admin_client, "Budget", "Roads")["id"] for _ in range(2))
    for agenda in (open_minutes, approved):
        _record_sign_in_name(agenda, member.sign_in_name)
    patch_agenda(admin_client, approved, meeting_date=HELD, minutes_status="approved")
    (migration,) = (m for m in MIGRATIONS if m.name == "names_of_members")
    with pool.connection() as conn:
        migration.apply(conn)
    for item in get_agenda(admin_client, open_minutes)["items"]:
        assert (item["presenter"], item["minutes_motion_by"], item["minutes_second_by"]) == ("Ana Ruiz", "Ana Ruiz", "Pat Lee")
        assert item["minutes_roll_call"] == [{"member": "Ana Ruiz", "vote": "aye"}, {"member": "Pat Lee", "vote": "nay"}]
    assert get_agenda(admin_client, approved)["items"][0]["presenter"] == member.sign_in_name
