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
"""Endless or oversized answers from other services are cut off instead of filling the server's memory."""

import io

import pytest
from fastapi import HTTPException

from app.credentials.crypto import encrypt_secret
from tests.support.payments import Endless, http_error, import_batch, ok, sql
from tests.support.questions import agree

GEMINI = "gemini-3.8-flash"
MUSE = "muse-ember-1.1"
TENANT = "11111111-2222-3333-4444-555555555555"


@pytest.fixture(params=["answer", "error"])
def answer(request):
    """The endless body, and what opening the connection does: return it, or raise it as an error."""
    body = Endless()

    def urlopen(*_args, **_kwargs):
        if request.param == "error":
            raise http_error(body)
        return body

    body.urlopen = urlopen
    return body


@pytest.mark.parametrize("model", [GEMINI, MUSE])
@pytest.mark.parametrize("streamed", [False, True])
def test_the_assistants_provider(api_client, monkeypatch, answer, model, streamed):
    from app.ai_assistant import providers

    monkeypatch.setattr(providers.urllib.request, "urlopen", answer.urlopen)
    with pytest.raises(HTTPException) as refused:
        if streamed:
            list(providers.stream_gemini_or_meta("key", model, {"contents": []}, enforce_budget=False))
        else:
            providers.call_gemini("key", model, {"contents": []}, enforce_budget=False)
    assert refused.value.status_code == 502
    assert answer.limited


@pytest.mark.parametrize(("size", "lines"), [(256 * 1024 + 1, 1), (100_000, 200)], ids=["long line", "many lines"])
def test_a_stream_that_ends_but_is_too_long(api_client, monkeypatch, size, lines):
    from app.ai_assistant import providers

    stream = io.BytesIO((b"data: {}".ljust(size) + b"\n") * lines)
    monkeypatch.setattr(providers.urllib.request, "urlopen", lambda *_a, **_k: stream)
    with pytest.raises(HTTPException) as refused:
        list(providers.stream_gemini_or_meta("key", GEMINI, {"contents": []}, enforce_budget=False))
    assert refused.value.status_code == 502


def test_stripe(admin_client, monkeypatch, answer):
    from app.payments import stripe_api

    monkeypatch.setattr(stripe_api.urllib.request, "urlopen", answer.urlopen)
    assert admin_client.put("/api/payments/admin/stripe", json={"secret_key": "sk_test_1"}).status_code in (400, 502)
    assert answer.limited


@pytest.mark.parametrize("ask", [
    lambda sso_oidc: sso_oidc.exchange_o365_code(TENANT, "id", "secret", "code", "https://city.example/cb", "verifier"),
    lambda sso_oidc: sso_oidc._fetch_o365_jwks(TENANT, force_refresh=True),
    lambda sso_oidc: sso_oidc._resolve_o365_tenant_guid("oakridge.example"),
], ids=["token", "keys", "discovery"])
def test_microsoft_sign_in(monkeypatch, ask):
    from app.sign_in import sso_oidc

    body = Endless()
    monkeypatch.setattr(sso_oidc.urllib.request, "urlopen", lambda *_a, **_k: body)
    with pytest.raises(ValueError, match="too large"):
        ask(sso_oidc)
    assert body.limited


def test_the_print_service(admin_client, monkeypatch, answer):
    batch = import_batch(admin_client)
    sql("INSERT INTO core_integrations (provider, enabled, api_key, config) VALUES ('print_mail', TRUE, %s, '{}')", encrypt_secret("k"))
    monkeypatch.setattr("app.other_sites.external_search.ssrf_safe_urlopen", answer.urlopen)
    res = ok(agree(admin_client, "POST", f"/api/utilities/batches/{batch['batch_id']}/mail"))
    assert (res["sent_count"], res["failed_count"]) == (0, 1)
    assert res["errors"][0]["error"] == "Print & Mail dispatch failed; check server logs"
    assert answer.limited
