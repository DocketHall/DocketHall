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

"""Translation between Gemini-shaped requests and replies, which the assistant uses, and each provider's own."""

from collections.abc import Iterator
import json
from typing import Any


def lowercase_schema_types(schema: Any) -> Any:
    """Convert Gemini-style uppercase JSON schema types (OBJECT, STRING) to standard lowercase."""
    if isinstance(schema, list):
        return [lowercase_schema_types(x) for x in schema]
    if not isinstance(schema, dict):
        return schema
    out: dict[str, Any] = {}
    for k, v in schema.items():
        if k == "type" and isinstance(v, str):
            out[k] = v.lower()
        else:
            out[k] = lowercase_schema_types(v)
    return out


def _system_messages(payload: dict) -> list[dict[str, Any]]:
    sys_parts = ((payload.get("systemInstruction") or {}).get("parts") or [])
    sys_text = "\n".join(str(p.get("text") or "") for p in sys_parts if isinstance(p, dict) and p.get("text")).strip()
    return [{"role": "system", "content": sys_text}] if sys_text else []


def _assistant_message(idx_msg: int, parts: list) -> dict[str, Any]:
    texts = [str(p.get("text") or "") for p in parts if isinstance(p, dict) and p.get("text") and not p.get("thought")]
    tcs = []
    for idx_fc, p in enumerate(parts):
        if isinstance(p, dict) and "functionCall" in p:
            fc = p["functionCall"] or {}
            tcs.append({
                "id": fc.get("id") or f"call_{idx_msg}_{idx_fc}",
                "type": "function",
                "function": {
                    "name": fc.get("name") or "",
                    "arguments": json.dumps(fc.get("args") or {}),
                },
            })
    assistant_msg: dict[str, Any] = {"role": "assistant", "content": "\n".join(texts).strip() or None}
    if tcs:
        assistant_msg["tool_calls"] = tcs
    return assistant_msg


def _user_messages(idx_msg: int, parts: list) -> list[dict[str, Any]]:
    """Tool results when there are any, and otherwise what the person typed."""
    fn_resps = [p["functionResponse"] for p in parts if isinstance(p, dict) and "functionResponse" in p]
    if fn_resps:
        return [
            {
                "role": "tool",
                "tool_call_id": fr.get("id") or f"call_{idx_msg - 1}_{idx_fr}",
                "content": json.dumps(fr.get("response") if fr.get("response") is not None else {}),
            }
            for idx_fr, fr in enumerate(fn_resps)
        ]
    texts = [str(p.get("text") or "") for p in parts if isinstance(p, dict) and p.get("text")]
    return [{"role": "user", "content": "\n".join(texts)}] if texts else []


def _openai_tools(payload: dict) -> list[dict[str, Any]]:
    tool_decls = []
    for t in payload.get("tools") or []:
        for fd in (t.get("functionDeclarations") or []):
            tool_decls.append({
                "type": "function",
                "function": {
                    "name": fd.get("name"),
                    "description": fd.get("description") or "",
                    "parameters": lowercase_schema_types(fd.get("parameters") or {"type": "object", "properties": {}}),
                },
            })
    return tool_decls


def gemini_payload_to_openai(model: str, payload: dict) -> dict:
    messages = _system_messages(payload)
    for idx_msg, msg in enumerate(payload.get("contents") or []):
        role = msg.get("role")
        parts = msg.get("parts") or []
        if role == "model":
            messages.append(_assistant_message(idx_msg, parts))
        else:
            messages.extend(_user_messages(idx_msg, parts))

    oa_payload: dict[str, Any] = {"model": model, "messages": messages}
    tool_decls = _openai_tools(payload)
    fc_mode = ((payload.get("toolConfig") or {}).get("functionCallingConfig") or {}).get("mode")
    if tool_decls and fc_mode != "NONE":
        oa_payload["tools"] = tool_decls
    return oa_payload


def openai_response_to_gemini(data: dict) -> dict:
    choices = data.get("choices") or []
    if not choices:
        return {"candidates": []}
    msg = choices[0].get("message") or {}
    parts: list[dict[str, Any]] = []
    if msg.get("content"):
        parts.append({"text": str(msg["content"])})
    for tc in msg.get("tool_calls") or []:
        fn = tc.get("function") or {}
        raw_args = fn.get("arguments") or "{}"
        try:
            args = json.loads(raw_args) if isinstance(raw_args, str) else (raw_args or {})
        except ValueError:
            args = {}
        fc: dict[str, Any] = {"name": fn.get("name") or "", "args": args}
        if tc.get("id"):
            fc["id"] = tc["id"]
        parts.append({"functionCall": fc})
    return {"candidates": [{"content": {"parts": parts}}]}


def _gemini_response(parts: list[dict[str, Any]]) -> dict:
    return {"type": "response", "data": {"candidates": [{"content": {"parts": parts}}]}}


class OpenAiStreamReply:
    """Puts together a streamed OpenAI-style reply, whose tool calls arrive in pieces."""

    def __init__(self) -> None:
        self._text: list[str] = []
        self._tool_calls: dict[int, dict[str, str]] = {}

    def add(self, chunk: Any) -> Iterator[str]:
        """Take one chunk, and yield the text in it that the reader should see now."""
        for choice in chunk.get("choices") or []:
            delta = choice.get("delta") or {}
            content = delta.get("content")
            if content:
                self._text.append(content)
                yield content
            for tc in delta.get("tool_calls") or []:
                self._add_tool_call(tc)

    def _add_tool_call(self, tc: dict) -> None:
        idx = int(tc.get("index") or 0)
        entry = self._tool_calls.setdefault(idx, {"id": "", "name": "", "arguments": ""})
        if tc.get("id"):
            entry["id"] = tc["id"]
        fn = tc.get("function") or {}
        if fn.get("name"):
            entry["name"] += fn["name"]
        if fn.get("arguments"):
            entry["arguments"] += fn["arguments"]

    def response(self) -> dict:
        """The whole reply, as the final Gemini-shaped event."""
        parts: list[dict[str, Any]] = []
        if self._text:
            parts.append({"text": "".join(self._text)})
        for idx in sorted(self._tool_calls):
            tc = self._tool_calls[idx]
            try:
                args = json.loads(tc["arguments"] or "{}")
            except ValueError:
                args = {}
            fc: dict[str, Any] = {"name": tc["name"], "args": args}
            if tc["id"]:
                fc["id"] = tc["id"]
            parts.append({"functionCall": fc})
        return _gemini_response(parts)


class GeminiStreamReply:
    """Puts together a streamed Gemini reply: all its text in one part, then its tool calls."""

    def __init__(self) -> None:
        self._text: list[str] = []
        self._calls: list[dict[str, Any]] = []

    def add(self, chunk: Any) -> Iterator[str]:
        """Take one chunk, and yield the text in it that the reader should see now."""
        cands = chunk.get("candidates") or []
        if not cands:
            return
        for p in (cands[0].get("content") or {}).get("parts") or []:
            if not isinstance(p, dict):
                continue
            if "functionCall" in p:
                self._calls.append(p)
            elif p.get("text") and not p.get("thought"):
                self._text.append(p["text"])
                yield p["text"]

    def response(self) -> dict:
        """The whole reply, as the final Gemini-shaped event."""
        parts: list[dict[str, Any]] = []
        if self._text:
            parts.append({"text": "".join(self._text)})
        parts.extend(self._calls)
        return _gemini_response(parts)
