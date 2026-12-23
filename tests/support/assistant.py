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


"""Running assistant tools the way the app does, and a stand-in for the AI provider."""

import io
import json
import time
from concurrent.futures import ThreadPoolExecutor

import httpx

ADMIN = {"id": 1, "username": "admin", "role": "admin", "permissions": ["*"]}
PUBLIC = {"id": 0, "username": "public", "role": "public", "permissions": []}
MARK = "<untrusted_document_content>"


def staff(*permissions):
    return {"id": 1, "username": "clerk", "role": "non_admin_staff", "permissions": list(permissions)}


def sql(query, *params):
    from app.db import pool

    with pool.connection() as conn:
        cur = conn.execute(query, params)
        return cur.fetchall() if cur.description else None


def command(client, path="/api/ai/command/stream", **request):
    """Ask the assistant and return how it ended, as an ordinary response: the answer, or the refusal."""
    res = client.post(path, **request)
    if res.status_code != 200:
        return res
    for block in res.text.split("\n\n"):
        event, _, data = block.partition("\n")
        if event in ("event: done", "event: error"):
            body = json.loads(data.removeprefix("data: "))
            if event == "event: done":
                return httpx.Response(200, json=body)
            return httpx.Response(body["status_code"], json={"detail": body["detail"]})
    raise AssertionError(f"The answer never ended: {res.text}")


def run(tool, /, user=ADMIN, **args):
    """What the model is told after the tool ran."""
    from app import ai_assistant

    return ai_assistant._execute_tool(tool, args, user)[0]


def done(tool, /, user=ADMIN, **args):
    res = run(tool, user, **args)
    assert res["ok"], res
    return res


def refused(tool, /, user=ADMIN, **args):
    res = run(tool, user, **args)
    assert res["ok"] is False, res
    return res["error"]


def while_uncommitted(query, params, action, meanwhile=lambda: None):
    """Start `action` while another transaction holds what `query` changed or locked. `meanwhile` runs as it waits."""
    from app.db import pool

    with ThreadPoolExecutor(1) as threads:
        with pool.connection() as conn, conn.transaction():
            conn.execute(query, params)
            job = threads.submit(action)
            for _ in range(60):
                waiting = sql("SELECT count(*) FROM pg_stat_activity WHERE wait_event_type = 'Lock' "
                              "AND datname = current_database()")[0][0]
                if waiting or job.done():
                    break
                time.sleep(0.05)
            meanwhile()
        return job.result(timeout=15)


def streamed(call):
    """Stand in for the streaming provider call with a fake of the plain one."""
    return lambda key, model, payload: iter([{"type": "response", "data": call(key, model, payload)}])


def fake_provider(monkeypatch, *answers):
    """Answer provider requests in order, repeating the last one. Returns the payloads that were sent.

    An answer is text, a list of (tool, args) calls, or an exception.
    """
    from app.ai_assistant import providers

    sent = []

    def urlopen(req, *_args, **_kwargs):
        answer = answers[min(len(sent), len(answers) - 1)]
        sent.append(json.loads(req.data))
        if isinstance(answer, Exception):
            raise answer
        parts = [{"text": answer}] if isinstance(answer, str) else [{"functionCall": {"name": n, "args": a}} for n, a in answer]
        body = json.dumps({"candidates": [{"content": {"parts": parts}}]})
        return io.BytesIO((f"data: {body}\n\n" if "streamGenerateContent" in req.full_url else body).encode())

    monkeypatch.setenv("GEMINI_API_KEY", "test-key-12345")
    monkeypatch.setattr(providers.urllib.request, "urlopen", urlopen)
    return sent
