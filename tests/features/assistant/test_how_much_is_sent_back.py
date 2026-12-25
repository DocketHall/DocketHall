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

"""What a long result loses, which history the model reads, and when a change is not offered for confirmation."""

import json
from types import SimpleNamespace

import pytest
from app.ai_assistant import catalog, confirmations, conversation, prompts

from tests.support.assistant import ADMIN, PUBLIC, fake_provider
from tests.support.payments import ok


def size(value):
    return len(json.dumps(value))


def test_a_result_that_just_fits_is_sent_whole():
    found = {"ok": True, "rows": ["x"] * 20}
    assert conversation.fit_result(found, size(found)) == found


@pytest.mark.parametrize("room", [400, 500, 503])
def test_a_trimmed_result_fits_with_its_note(room):
    sent = conversation.fit_result({"rows": ["x"] * 200}, room)
    assert sent["rows"] and size(sent) <= room


def test_no_more_is_left_out_than_has_to_be():
    # Room for exactly fifty rows beside what is set aside for the note.
    room = size({"rows": ["x"] * 50}) + size(conversation._LEFT_OUT) + 20
    assert conversation.fit_result({"rows": ["x"] * 200}, room)["rows"] == ["x"] * 50


def test_earlier_messages_keep_who_said_them():
    history = [{"role": "user", "text": "Hi"}, {"role": "model", "text": "Hello"}]
    sent = prompts.opening_messages("Next", history, None, public_mode=False)
    assert [m["role"] for m in sent] == ["user", "model", "user"]


def test_a_module_tool_cannot_take_the_name_of_a_shared_one(monkeypatch):
    module = SimpleNamespace(id="sheds", assistant_tools=[SimpleNamespace(name="search_help")])
    monkeypatch.setattr(catalog, "get_all_registered_modules", lambda: [module])
    with pytest.raises(RuntimeError, match="sheds: search_help$"):
        catalog.refuse_modules_that_reuse_a_name()


def test_a_confirmation_still_works_in_its_last_second(monkeypatch):
    now = 1_800_000_000
    monkeypatch.setattr(confirmations.time, "time", lambda: now)
    token = confirmations.sign_action("create_todo", {"title": "Salt"}, ADMIN)
    monkeypatch.setattr(confirmations.time, "time", lambda: now + 900)
    assert confirmations.verify_action("create_todo", {"title": "Salt"}, token, ADMIN)


def told_about_a_change(monkeypatch, user, **options):
    """What the model hears, and the reply, when it asks to make a change."""
    sent = fake_provider(monkeypatch, [("create_todo", {"title": "Salt"})], "Sorry")
    reply = conversation.run_command("Add it", [], user, **options)
    return sent[1]["contents"][-1]["parts"][0]["functionResponse"]["response"], reply


def test_a_change_the_person_may_not_make_is_not_proposed(admin_client, monkeypatch):
    ok(admin_client.patch("/api/modules/admin/agendas", json={"enabled": False}))
    told, reply = told_about_a_change(monkeypatch, ADMIN)
    assert told == {"ok": False, "error": "The 'agendas' module is currently disabled."}
    assert reply["pending_actions"] == []


def test_the_public_assistant_proposes_nothing_even_if_a_tool_allows_residents(api_app, monkeypatch):
    monkeypatch.setattr(conversation, "check_tool_access", lambda *_: None)
    told, reply = told_about_a_change(monkeypatch, PUBLIC, public_mode=True)
    assert told == {"ok": False, "error": "Write actions are not available on the public portal."}
    assert reply["reply"] == "Sorry"
