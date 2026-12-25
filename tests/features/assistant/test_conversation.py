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

"""The conversation with the model: what the reader is sent, which tools run, and how it ends. No database is used."""

import asyncio
import threading
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.ai_assistant import conversation, prompts, streaming
from tests.support.assistant import ADMIN, PUBLIC, fake_connection

LOOKUP, CHANGE = "search_records", "create_todo"


def says(text):
    return [{"text": text}]


def calls(*tools):
    return [{"functionCall": {"name": name, "args": {}, "id": f"call-{name}"}} for name in tools]


@pytest.fixture()
def model(monkeypatch):
    """Answers in order, repeating the last one, and keeps what was sent, which tools ran and what was audited."""
    seen = SimpleNamespace(answers=[says("Hi")], sent=[], ran=[], audited=[])

    def reply(payload):
        parts = seen.answers[min(len(seen.sent), len(seen.answers) - 1)]
        # The list of messages grows as the conversation goes on, so keep it as it was sent.
        seen.sent.append({**payload, "contents": list(payload["contents"])})
        return parts

    def stream(_key, _model, payload, **_options):
        parts = reply(payload)
        yield from ({"type": "text_delta", "text": p["text"]} for p in parts if "text" in p)
        yield {"type": "response", "data": {"candidates": [{"content": {"parts": parts}}]}}

    def run_tool(name, _args, _user):
        seen.ran.append(name)
        return {"ok": True, "found": name}, None

    monkeypatch.setattr(conversation, "load_gemini_config", lambda: ("key", "gemini-3.8-flash", "env"))
    monkeypatch.setattr(conversation, "allowed_tools_for_user", lambda _user: [{"name": n} for n in (LOOKUP, CHANGE, "get_permit_details")])
    monkeypatch.setattr(conversation, "check_tool_access", lambda *_: None)
    monkeypatch.setattr(conversation, "execute_tool", run_tool)
    monkeypatch.setattr(conversation, "record_audit", lambda *args: seen.audited.append(args))
    monkeypatch.setattr(conversation, "call_gemini", lambda _key, _model, payload, **_options: {"candidates": [{"content": {"parts": reply(payload)}}]})
    monkeypatch.setattr(conversation, "stream_gemini_or_meta", stream)
    monkeypatch.setattr(prompts, "pool", SimpleNamespace(connection=fake_connection))
    monkeypatch.setattr(prompts, "load_external_search_urls", list)
    return seen


def ask(user=ADMIN, **options):
    return conversation.run_command("Hello there", [], user, **options)


def told(payload):
    """What the tools answered, as the model was told in the last message."""
    return {p["functionResponse"]["name"]: p["functionResponse"]["response"] for p in payload["contents"][-1]["parts"]}


def test_the_reader_sees_text_as_it_comes_and_which_tool_runs(model):
    model.answers = [[*says("Let me look."), *calls(LOOKUP)], says("Found it.")]
    events = []
    reply = ask(on_event=lambda name, data: events.append((name, data.get("text"))))
    # "reset" clears what the model said before it used a tool.
    assert events == [("delta", "Let me look."), ("reset", None), ("status", "Running search records…"), ("delta", "Found it.")]
    assert reply == {"reply": "Found it.", "actions": [], "pending_actions": []}


def test_a_tools_answer_goes_back_with_the_number_of_its_call(model):
    model.answers = [calls(LOOKUP), says("Found it.")]
    ask()
    assert model.sent[1]["contents"][-1]["parts"] == [
        {"functionResponse": {"name": LOOKUP, "response": {"ok": True, "found": LOOKUP}, "id": f"call-{LOOKUP}"}}
    ]


def test_the_models_own_thoughts_are_left_out(model):
    model.answers = [[{"text": "Hmm", "thought": True}, *says("Yes.")]]
    assert ask()["reply"] == "Yes."


def test_a_model_that_keeps_calling_tools_is_stopped_and_made_to_answer(model):
    model.answers = [calls(LOOKUP)] * 8 + [says("Not found.")]
    assert ask()["reply"] == "Not found."
    assert model.ran == [LOOKUP] * 8
    assert [p.get("toolConfig") for p in model.sent] == [None] * 8 + [{"functionCallingConfig": {"mode": "NONE"}}]


def test_residents_get_fewer_rounds(model):
    model.answers = [calls(LOOKUP)] * conversation.PUBLIC_LIMITS.rounds + [says("Not found.")]
    assert ask(PUBLIC, public_mode=True)["reply"] == "Not found."
    assert len(model.ran) == conversation.PUBLIC_LIMITS.rounds < conversation.STAFF_LIMITS.rounds


@pytest.mark.parametrize("user,public,most", [(ADMIN, False, conversation.STAFF_LIMITS), (PUBLIC, True, conversation.PUBLIC_LIMITS)])
def test_only_so_many_tools_run_at_once_and_for_one_question(model, user, public, most):
    model.answers = [calls(*[LOOKUP] * 100)] * 3 + [says("Enough.")]
    assert ask(user, public_mode=public)["reply"] == "Enough."
    assert len(model.ran) == min(most.calls, 3 * most.calls_a_round)
    # Every call is still answered, which the provider requires.
    answers = [p["functionResponse"]["response"] for p in model.sent[1]["contents"][-1]["parts"]]
    assert len(answers) == 100
    assert [a["ok"] for a in answers] == [True] * most.calls_a_round + [False] * (100 - most.calls_a_round)


@pytest.mark.parametrize("user,public,most", [(ADMIN, False, conversation.STAFF_LIMITS), (PUBLIC, True, conversation.PUBLIC_LIMITS)])
def test_one_question_searches_other_websites_only_so_often(model, monkeypatch, user, public, most):
    search = "search_external_website"
    monkeypatch.setattr(conversation, "allowed_tools_for_user", lambda _user: [{"name": search}, {"name": LOOKUP}])
    model.answers = [calls(*[search] * 5)] * 3 + [calls(LOOKUP), says("Enough.")]
    assert ask(user, public_mode=public)["reply"] == "Enough."
    assert model.ran == [search] * most.website_searches + [LOOKUP]


def test_a_long_result_loses_the_end_of_its_list(model, monkeypatch):
    found = [{"n": n, "text": "x" * 1000} for n in range(500)]
    monkeypatch.setattr(conversation, "execute_tool", lambda *_: ({"ok": True, "records": found}, None))
    model.answers = [calls(LOOKUP), says("Found it.")]
    ask(PUBLIC, public_mode=True)
    sent = told(model.sent[1])[LOOKUP]
    assert 1 < len(sent["records"]) < 40 and sent["records"] == found[: len(sent["records"])]
    assert "left out" in sent["left_out"] and len(found) == 500


def test_a_long_text_is_not_cut(model, monkeypatch):
    monkeypatch.setattr(conversation, "execute_tool", lambda *_: ({"ok": True, "text": "x" * 500_000}, None))
    model.answers = [calls(LOOKUP), says("Too long.")]
    ask()
    assert told(model.sent[1])[LOOKUP]["ok"] is False


def test_the_results_of_one_question_are_limited_together(model, monkeypatch):
    monkeypatch.setattr(conversation, "execute_tool", lambda *_: ({"ok": True, "text": "x" * 30_000}, None))
    model.answers = [calls(*[LOOKUP] * 5), says("Found it.")]
    ask(PUBLIC, public_mode=True)
    answers = [p["functionResponse"]["response"]["ok"] for p in model.sent[1]["contents"][-1]["parts"]]
    assert answers == [True] * 2 + [False] * 3


def test_a_model_with_nothing_to_say_is_asked_once_more(model):
    model.answers = [[]]
    assert ask()["reply"] == "I couldn't find an answer or propose an action for that request."
    assert len(model.sent) == 2


def test_only_the_tools_given_for_a_task_can_be_used(model):
    model.answers = [calls(LOOKUP, CHANGE), says("Done.")]
    reply = ask(allowed_tools={LOOKUP})
    assert [d["name"] for d in model.sent[0]["tools"][0]["functionDeclarations"]] == [LOOKUP]
    assert model.ran == [LOOKUP] and reply["pending_actions"] == []
    assert told(model.sent[1])[CHANGE] == {"ok": False, "error": "Tool 'create_todo' is not permitted in this context."}


def test_a_tool_that_breaks_does_not_end_the_conversation(model, monkeypatch):
    def broken(*_args):
        raise RuntimeError("no such column")

    monkeypatch.setattr(conversation, "execute_tool", broken)
    model.answers = [calls(LOOKUP), says("Sorry.")]
    assert ask()["reply"] == "Sorry."
    assert told(model.sent[1])[LOOKUP] == {"ok": False, "error": "Tool execution failed"}


def test_a_change_is_proposed_and_not_made(model):
    model.answers = [calls(CHANGE), []]
    reply = ask()
    assert model.ran == [] and reply["actions"] == []
    assert [a["tool"] for a in reply["pending_actions"]] == [CHANGE]
    assert reply["reply"].startswith("Proposed change (please confirm): ")
    assert model.audited[0][1:3] == ("ai.command", "ai_command") and model.audited[0][-1].endswith("Proposed: 1")


def test_no_tool_runs_once_the_reader_has_left(model):
    gone = threading.Event()
    model.answers = [[*says("Let me look."), *calls(LOOKUP)]]
    ask(on_event=lambda *_: gone.set(), cancel_event=gone)
    assert model.ran == []


@pytest.mark.parametrize("leaves_at", ["delta", "status"])
def test_the_model_is_not_asked_again_once_the_reader_has_left(model, leaves_at):
    gone = threading.Event()
    model.answers = [[*says("Let me look."), *calls(LOOKUP)]]
    ask(on_event=lambda name, _data: gone.set() if name == leaves_at else None, cancel_event=gone)
    assert len(model.sent) == 1


def test_an_answer_about_a_permit_says_it_is_only_advice(model):
    model.answers = [calls("get_permit_details"), says("It meets the code.")]
    events = []
    reply = ask(on_event=lambda name, data: events.append((name, data.get("text"))))["reply"]
    note = reply.removeprefix("It meets the code.")
    assert note.startswith("\n\n*Note: This AI-generated analysis is advisory only")
    assert events[-1] == ("delta", note)


def test_nothing_is_asked_without_a_key_or_a_tool(model, monkeypatch):
    with pytest.raises(HTTPException) as no_tool:
        ask(allowed_tools={"list_users"})
    monkeypatch.setattr(conversation, "load_gemini_config", lambda: ("", "gemini-3.8-flash", "none"))
    with pytest.raises(HTTPException) as no_key:
        ask()
    assert (no_tool.value.status_code, no_key.value.status_code) == (403, 400)
    assert model.sent == model.audited == []


def streamed_to(user, monkeypatch, run, **options):
    """Everything the reader is sent when the conversation is ``run``."""
    monkeypatch.setattr(streaming, "run_command", run)

    async def read():
        return "".join([part async for part in streaming.stream_answer("Hello there", [], user, None, **options).body_iterator])

    return asyncio.run(read())


def refuse(error):
    def run(*_args, **_kwargs):
        raise error

    return run


@pytest.mark.parametrize("error,staff_see,residents_see", [
    (HTTPException(429, "Daily AI spend limit ($1.00/day) reached"),
     '{"detail": "Daily AI spend limit ($1.00/day) reached", "status_code": 429}',
     '{"detail": "The assistant is not available right now. Please try again later, or contact City Hall.", "status_code": 429}'),
    (HTTPException(400, "No key"), '{"detail": "No key", "status_code": 400}', '{"detail": "No key", "status_code": 400}'),
    (RuntimeError("key sk-12345"),
     '{"detail": "AI request failed", "status_code": 500}', '{"detail": "AI request failed", "status_code": 500}'),
])
def test_a_refusal_is_the_last_thing_the_reader_is_sent(monkeypatch, error, staff_see, residents_see):
    assert streamed_to(ADMIN, monkeypatch, refuse(error)) == f"event: error\ndata: {staff_see}\n\n"
    assert streamed_to(PUBLIC, monkeypatch, refuse(error), public_mode=True) == f"event: error\ndata: {residents_see}\n\n"


def test_the_whole_answer_is_the_last_thing_the_reader_is_sent(monkeypatch):
    def run(*_args, on_event, **_kwargs):
        on_event("delta", {"text": "Hi"})
        return {"reply": "Hi"}

    assert streamed_to(ADMIN, monkeypatch, run) == 'event: delta\ndata: {"text": "Hi"}\n\nevent: done\ndata: {"reply": "Hi"}\n\n'


def test_the_end_reaches_the_reader_when_the_most_events_are_waiting(monkeypatch):
    monkeypatch.setattr(streaming, "MAX_WAITING_EVENTS", 3)
    events = streaming._Events()
    for number in range(3):
        events.send("delta", {"text": str(number)})
    events.end()
    # Taken with a time limit, because a reader who is never told of the end waits for ever.
    assert [events.waiting.get(timeout=2) for _ in range(4)] == [*(("delta", {"text": str(n)}) for n in range(3)), None]
