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

"""What is said to one provider, and heard from it, in the words of the other."""

import json

from app.ai_assistant import provider_formats as formats


def messages(*contents, system=None):
    payload = {"contents": list(contents)}
    if system:
        payload["systemInstruction"] = {"parts": system}
    return formats.gemini_payload_to_openai("muse-ember-1.1", payload)["messages"]


def test_only_the_type_names_of_a_schema_are_lowercased():
    schema = {
        "type": "OBJECT",
        "description": "Say HI",
        "required": ["type"],
        "properties": {"type": {"type": "STRING", "enum": ["OPEN"]}, "when": {"anyOf": [{"type": "NULL"}]}},
    }
    assert formats.lowercase_schema_types(schema) == {
        "type": "object",
        "description": "Say HI",
        "required": ["type"],
        "properties": {"type": {"type": "string", "enum": ["OPEN"]}, "when": {"anyOf": [{"type": "null"}]}},
    }


def test_parts_without_text_leave_no_gap_in_what_is_sent():
    parts = [{"text": "one"}, {"inlineData": {}}, {"text": "two"}]
    sent = messages({"role": "user", "parts": parts}, system=parts)
    assert sent == [{"role": "system", "content": "one\ntwo"}, {"role": "user", "content": "one\ntwo"}]


def test_a_turn_with_nothing_to_read_is_not_sent():
    assert messages({"role": "user", "parts": [{"inlineData": {}}]}) == []


def test_the_models_turn_carries_its_text_and_tool_calls_and_not_its_thoughts():
    parts = [{"text": "weighing it", "thought": True}, {"text": "Looking."}, {"functionCall": {"id": "a1", "name": "list_forms", "args": {"q": "dog"}}}]
    [sent] = messages({"role": "model", "parts": parts})
    assert sent == {
        "role": "assistant",
        "content": "Looking.",
        "tool_calls": [{"id": "a1", "type": "function", "function": {"name": "list_forms", "arguments": '{"q": "dog"}'}}],
    }


def test_tool_results_are_sent_as_results():
    parts = [{"functionResponse": {"id": "a1", "response": {"ok": True}}}, {"functionResponse": {"id": "a2"}}]
    sent = messages({"role": "user", "parts": parts})
    assert [(m["role"], m["tool_call_id"], json.loads(m["content"])) for m in sent] == [("tool", "a1", {"ok": True}), ("tool", "a2", {})]


def test_a_reply_with_no_choices_has_no_candidates():
    assert formats.openai_response_to_gemini({"choices": []}) == {"candidates": []}


def test_a_streamed_chunk_shows_the_reader_text_only():
    reply = formats.GeminiStreamReply()
    assert list(reply.add({"usageMetadata": {"promptTokenCount": 3}})) == []
    parts = [{"text": "hmm", "thought": True}, {"inlineData": {}}, {"text": "Hello"}]
    assert list(reply.add({"candidates": [{"content": {"parts": parts}}]})) == ["Hello"]
    assert reply.response()["data"]["candidates"][0]["content"]["parts"] == [{"text": "Hello"}]
