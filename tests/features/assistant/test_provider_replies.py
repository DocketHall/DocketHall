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

"""How much of a provider's answer is read, and what a call that goes wrong costs."""

import io
import json
import urllib.error
import urllib.request

import pytest
from fastapi import HTTPException

from app.ai_assistant import providers

GEMINI, MUSE = "gemini-3.8-flash", "muse-ember-1.1"
ASK = {"contents": [{"role": "user", "parts": [{"text": "Hello"}]}]}


def answer_with(monkeypatch, body):
    def urlopen(*_args, **_kwargs):
        if isinstance(body, Exception):
            raise body
        return io.BytesIO(body)

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)


def ask(model):
    return providers.call_gemini("test-key-12345", model, ASK, enforce_budget=False)


def http_error(code, body=None):
    return urllib.error.HTTPError("https://provider.example", code, "no", {}, body or io.BytesIO(b"{}"))


@pytest.mark.parametrize("model", [GEMINI, MUSE])
def test_an_answer_of_the_largest_size_is_read(api_client, monkeypatch, model):
    monkeypatch.setattr(providers, "_MAX_UPSTREAM_JSON_BYTES", 100)
    answer_with(monkeypatch, b'{"candidates": []}'.ljust(100))
    assert ask(model) == {"candidates": []}


@pytest.mark.parametrize("model", [GEMINI, MUSE])
def test_a_longer_answer_is_refused(api_client, monkeypatch, model):
    monkeypatch.setattr(providers, "_MAX_UPSTREAM_JSON_BYTES", 100)
    # Padded with spaces, so that any part of it that was kept would still be good JSON.
    answer_with(monkeypatch, b'{"candidates": []}'.ljust(150))
    with pytest.raises(HTTPException) as refused:
        ask(model)
    assert (refused.value.status_code, refused.value.detail) == (502, "AI provider request failed")


def test_only_the_start_of_an_error_from_the_provider_is_read(api_client, monkeypatch):
    sizes = []

    class Body(io.BytesIO):
        def read(self, size=-1):
            sizes.append(size)
            return super().read(size)

    answer_with(monkeypatch, http_error(500, Body(b"broken")))
    with pytest.raises(HTTPException):
        ask(GEMINI)
    assert sizes == [64 * 1024]


@pytest.mark.parametrize("code,requests", [(400, 0), (499, 0), (500, 1)])
def test_only_a_request_the_provider_turned_away_costs_nothing(api_client, monkeypatch, code, requests):
    answer_with(monkeypatch, http_error(code))
    with pytest.raises(HTTPException, match=f"HTTP {code}"):
        ask(GEMINI)
    assert providers.get_today_usage()[1] == requests


@pytest.mark.parametrize("model,body", [(GEMINI, {"usageMetadata": {}}), (MUSE, {"usage": {}})])
def test_an_answer_that_reports_no_usage_is_charged_the_estimate(api_client, monkeypatch, model, body):
    answer_with(monkeypatch, json.dumps(body).encode())
    ask(model)
    assert providers.get_today_usage() == (pytest.approx(0.01), 1)


def test_thinking_is_paid_for_as_output(api_client):
    providers.record_gemini_usage(GEMINI, {"usageMetadata": {"candidatesTokenCount": 1000, "thoughtsTokenCount": 500}})
    assert providers.get_today_usage()[0] == pytest.approx(1500 * 2.50 / 1_000_000)


def test_a_stream_that_can_only_be_iterated_is_read():
    assert list(providers._iter_sse_json([b'data: {"a": 1}\n', b"\n"])) == [{"a": 1}]


def test_a_line_and_a_stream_of_the_largest_size_are_read(monkeypatch):
    line = b'data: {"a": 1}\n'
    monkeypatch.setattr(providers, "_MAX_SSE_LINE_BYTES", len(line))
    monkeypatch.setattr(providers, "_MAX_SSE_TOTAL_BYTES", len(line) + 1)
    assert list(providers._iter_sse_json(io.BytesIO(line + b"\n"))) == [{"a": 1}]
