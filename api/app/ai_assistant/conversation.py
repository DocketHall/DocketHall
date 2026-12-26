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

"""The conversation with the model: it is asked, runs the tools it calls for, and is asked again until it answers."""

import copy
import json
import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass, field

from fastapi import HTTPException

from ..audit import record_audit
from . import prompts
from .catalog import allowed_tools_for_user, check_tool_access, is_read_only_tool
from .confirmations import propose_action
from .executor import execute_tool
from .providers import call_gemini, load_gemini_config, stream_gemini_or_meta

logger = logging.getLogger(__name__)

NO_ANSWER = "I couldn't find an answer or propose an action for that request."


@dataclass(frozen=True)
class Limits:
    """How much one question may make the assistant do. What a tool finds is counted in characters."""

    rounds: int
    calls_a_round: int
    calls: int
    website_searches: int  # each opens several pages of the city's other websites
    result: int
    results: int


# Staff may ask for many changes at once, such as a whole agenda.
STAFF_LIMITS = Limits(rounds=8, calls_a_round=25, calls=60, website_searches=10, result=120_000, results=400_000)
PUBLIC_LIMITS = Limits(rounds=5, calls_a_round=5, calls=12, website_searches=3, result=40_000, results=70_000)
_ENOUGH_CALLS = {"ok": False, "error": "Not run: this question has used as many tools as it may. Answer from what was already found."}
_TOO_LONG = {"ok": False, "error": "What was found is too long to read here. Ask for something narrower, or answer from what was already found."}
_LEFT_OUT = "Some of what was found was left out because it is too long. Search for something narrower to see the rest."

_ANSWER_NOW = (
    "Based on the search results above, please answer the question directly. If the requested information was not found in the searched records or websites, state clearly what you searched and that it was not found."
)
_ONLY_ADVICE_AFTER = {"get_permit_details", "get_complaint_details"}
_ONLY_ADVICE = (
    "\n\n*Note: This AI-generated analysis is advisory only and may contain errors or omissions. "
    "All findings and code interpretations must be independently verified by qualified municipal staff "
    "before making a determination.*"
)


def _texts(parts: list) -> list[str]:
    """What the model said, without its thoughts."""
    return [p["text"] for p in parts if isinstance(p, dict) and p.get("text") and not p.get("thought")]


def _size(value: object) -> int:
    return len(json.dumps(value, ensure_ascii=False, default=str))


def _lists_in(value: object) -> list[list]:
    if isinstance(value, dict):
        return [found for inner in value.values() for found in _lists_in(inner)]
    if isinstance(value, list):
        return [value, *(found for inner in value for found in _lists_in(inner))]
    return []


def fit_result(result: dict, room: int) -> dict:
    """What a tool found, without the end of its longest lists if it is too long. Text is never cut in the middle."""
    size = _size(result)
    if size <= room:
        return result
    result = copy.deepcopy(result)
    room -= _size(_LEFT_OUT) + 20
    while size > room:
        longest = max(_lists_in(result), key=_size, default=None)
        if not longest:
            return _TOO_LONG
        size -= _size(longest.pop()) + 2
    return {**result, "left_out": _LEFT_OUT}


@dataclass
class _Conversation:
    api_key: str
    model: str
    user: dict
    instructions: str
    contents: list[dict]
    declarations: list[dict]
    allowed_tools: set[str] | None
    public_mode: bool
    on_event: Callable[[str, dict], None] | None
    cancel_event: threading.Event | None
    actions: list[dict] = field(default_factory=list)
    pending: list[dict] = field(default_factory=list)
    used_tools: set[str] = field(default_factory=set)
    calls: int = 0
    website_searches: int = 0
    found: int = 0  # characters of results so far

    @property
    def limits(self) -> Limits:
        return PUBLIC_LIMITS if self.public_mode else STAFF_LIMITS

    def _tell(self, event: str, data: dict) -> None:
        if self.on_event is not None:
            self.on_event(event, data)

    def _cancelled(self) -> bool:
        return self.cancel_event is not None and self.cancel_event.is_set()

    def _send(self, payload: dict) -> dict:
        if self.on_event is None:
            return call_gemini(self.api_key, self.model, payload, public=self.public_mode)
        response: dict = {"candidates": []}
        stream = stream_gemini_or_meta(self.api_key, self.model, payload, public=self.public_mode)
        try:
            for event in stream:
                if self._cancelled():
                    break
                if event.get("type") == "text_delta":
                    self._tell("delta", {"text": event.get("text") or ""})
                elif event.get("type") == "response":
                    response = event.get("data") or response
        finally:
            # A stream left early is charged when it closes, which must happen for this city, now.
            if hasattr(stream, "close"):
                stream.close()
        return response

    def _ask(self, **options: dict) -> list | None:
        """The parts of the model's next message, or None if it sent none."""
        response = self._send({
            "systemInstruction": {"parts": [{"text": self.instructions}]},
            "contents": self.contents,
            "tools": [{"functionDeclarations": self.declarations}],
            **options,
        })
        candidates = response.get("candidates") or []
        return (candidates[0].get("content") or {}).get("parts") or [] if candidates else None

    def _run_read_only(self, name: str, args: dict) -> dict:
        try:
            result, card = execute_tool(name, args, self.user)
        except Exception:
            logger.warning("AI read-only tool '%s' failed", name, exc_info=True)
            return {"ok": False, "error": "Tool execution failed"}
        if card:
            self.actions.append(card)
        return result

    def _use_tool(self, name: str, args: dict) -> dict:
        """What the model is told about its call: what a tool found, that a change was proposed, or why neither."""
        self._tell("status", {"text": f"Running {name.replace('_', ' ')}…"})
        self.used_tools.add(name)
        if self.allowed_tools is not None and name not in self.allowed_tools:
            return {"ok": False, "error": f"Tool '{name}' is not permitted in this context."}
        if is_read_only_tool(name):
            return self._run_read_only(name, args)
        if denied := check_tool_access(name, self.user):
            return {"ok": False, "error": denied}
        if self.public_mode:
            return {"ok": False, "error": "Write actions are not available on the public portal."}
        return propose_action(name, args, self.user, self.pending)

    def _use_tool_within_limits(self, name: str, args: dict, place: int) -> dict:
        if place >= self.limits.calls_a_round or self.calls >= self.limits.calls:
            return _ENOUGH_CALLS
        if name == "search_external_website":
            if self.website_searches >= self.limits.website_searches:
                return _ENOUGH_CALLS
            self.website_searches += 1
        self.calls += 1
        result = fit_result(self._use_tool(name, args), min(self.limits.result, self.limits.results - self.found))
        self.found += _size(result)
        return result

    def _answer_call(self, call: dict, place: int) -> dict:
        name = call.get("name", "")
        answer = {"name": name, "response": self._use_tool_within_limits(name, call.get("args") or {}, place)}
        if call.get("id"):
            answer["id"] = call["id"]
        return {"functionResponse": answer}

    def use_tools_until_answered(self) -> str:
        """The model's answer, or "" if it stopped without one or used up its rounds."""
        for _ in range(self.limits.rounds):
            if self._cancelled():
                break
            parts = self._ask()
            if parts is None:
                break
            self.contents.append({"role": "model", "parts": parts})
            calls = [p["functionCall"] for p in parts if isinstance(p, dict) and "functionCall" in p]
            texts = _texts(parts)
            if not calls:
                return "\n".join(texts).strip()
            if texts:
                self._tell("reset", {})
            self.contents.append({"role": "user", "parts": [self._answer_call(call, place) for place, call in enumerate(calls)]})
        return ""

    def answer_from_what_was_found(self) -> str:
        """Ask once more, with the tools closed."""
        self.contents.append({"role": "user", "parts": [{"text": _ANSWER_NOW}]})
        parts = self._ask(toolConfig={"functionCallingConfig": {"mode": "NONE"}})
        return "\n".join(_texts(parts or [])).strip()

    def reply(self) -> str:
        text = self.use_tools_until_answered()
        if not text and not self.actions and not self.pending and not self._cancelled():
            text = self.answer_from_what_was_found()
        if not text and self.pending:
            text = "Proposed change (please confirm): " + "; ".join(p["title"] for p in self.pending)
        elif not text and self.actions:
            text = "Done: " + "; ".join(a["summary"] for a in self.actions)
        if text and self.used_tools & _ONLY_ADVICE_AFTER:
            text += _ONLY_ADVICE
            self._tell("delta", {"text": _ONLY_ADVICE})
        return text or NO_ANSWER


def run_command(
    prompt: str,
    history: list[dict],
    user: dict,
    page_context: dict | None = None,
    *,
    public_mode: bool = False,
    allowed_tools: set[str] | None = None,
    on_event: Callable[[str, dict], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> dict:
    api_key, model, _ = load_gemini_config()
    if not api_key:
        raise HTTPException(status_code=400, detail="AI API key is not configured. Ask an administrator to add it in the AI Assistant settings.")

    declarations = allowed_tools_for_user(user)
    if allowed_tools is not None:
        declarations = [d for d in declarations if d.get("name") in allowed_tools]
    if not declarations:
        raise HTTPException(status_code=403, detail="Your account does not have permission to use any AI Assistant tools.")

    talk = _Conversation(
        api_key, model, user,
        instructions=prompts.instructions(None if public_mode else user),
        contents=prompts.opening_messages(prompt, history, page_context, public_mode=public_mode),
        declarations=declarations,
        allowed_tools=allowed_tools,
        public_mode=public_mode,
        on_event=on_event,
        cancel_event=cancel_event,
    )
    reply = talk.reply()
    if not public_mode:
        record_audit(user["username"], "ai.command", "ai_command", "", f"Prompt: {prompt[:120]} | Proposed: {len(talk.pending)}")
    return {
        "reply": reply,
        "actions": [] if public_mode else talk.actions,
        "pending_actions": [] if public_mode else talk.pending,
    }
