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


"""What is accepted from Microsoft: tenant names, the size of an answer, saved keys and the parts of a token."""

import io
import json
import time
from types import SimpleNamespace

import jwt
import pytest
from app.sign_in import sso_oidc
from cryptography.hazmat.primitives.asymmetric import rsa

from tests.features.accounts.test_microsoft_sign_in import _b64u, _make_signed_jwt

TENANT = "11111111-1111-1111-1111-111111111111"
OTHER = "22222222-2222-2222-2222-222222222222"
ISSUER = f"https://login.microsoftonline.com/{TENANT}/v2.0"


@pytest.fixture(autouse=True)
def no_saved_keys():
    sso_oidc._JWKS_CACHE.clear()
    yield
    sso_oidc._JWKS_CACHE.clear()


def answering(monkeypatch, document, *, size=None):
    """Makes Microsoft answer with this document, padded to `size` bytes. Returns the requests made."""
    body = json.dumps(document).encode()
    if size:
        body += b" " * (size - len(body))
    asked = []
    monkeypatch.setattr(
        sso_oidc.http_client, "vendor_urlopen", lambda _vendor, request: asked.append(request) or io.BytesIO(body)
    )
    return asked


def exchange(tenant=TENANT):
    return sso_oidc.exchange_o365_code(tenant, "client", "secret", "code", "https://city.example/cb", "verifier")


ASKING = {
    "token": (exchange, {"id_token": "x"}),
    "keys": (lambda tenant=TENANT: sso_oidc._fetch_o365_jwks(tenant), {"keys": []}),
    "discovery": (lambda tenant="contoso.onmicrosoft.com": sso_oidc._resolve_o365_tenant_guid(tenant), {"issuer": ISSUER}),
}


@pytest.mark.parametrize("unset", ["", "  ", None])
def test_no_tenant_is_not_a_wrong_tenant(unset):
    assert sso_oidc.validate_o365_tenant_id(unset) == ""


@pytest.mark.parametrize("what", sorted(ASKING))
def test_nothing_is_asked_of_microsoft_without_a_tenant(monkeypatch, what):
    ask, document = ASKING[what]
    asked = answering(monkeypatch, document)
    with pytest.raises(ValueError, match="Missing tenant_id"):
        ask("")
    assert asked == []


@pytest.mark.parametrize("what", sorted(ASKING))
def test_an_answer_of_exactly_the_largest_size_is_read(monkeypatch, what):
    ask, document = ASKING[what]
    answering(monkeypatch, document, size=sso_oidc._MAX_OIDC_RESP_BYTES)
    assert ask()


@pytest.mark.parametrize("issuer", [
    "https://elsewhere.example/v2.0",
    "https://login.microsoftonline.com/" + "-" * 36 + "/v2.0",
])
def test_a_discovery_answer_without_a_tenant_number_is_refused(monkeypatch, issuer):
    answering(monkeypatch, {"issuer": issuer})
    with pytest.raises(ValueError, match="Unable to resolve tenant GUID"):
        sso_oidc._resolve_o365_tenant_guid("contoso.onmicrosoft.com")


def test_saved_signing_keys_are_used_for_half_an_hour(monkeypatch):
    clock = [10_000.0]
    monkeypatch.setattr(sso_oidc, "time", SimpleNamespace(monotonic=lambda: clock[0], time=time.time))
    asked = answering(monkeypatch, {"keys": []})
    for later, requests in ((0, 1), (1799, 1), (1801, 2)):
        clock[0] = 10_000.0 + later
        sso_oidc._fetch_o365_jwks(TENANT)
        assert len(asked) == requests, later


def signed(monkeypatch, *, before_refresh=None, tid=TENANT, ends_in=300):
    """A signed token, with Microsoft publishing its key."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    numbers = key.public_key().public_numbers()
    ours = {"kid": "k1", "n": _b64u(numbers.n.to_bytes(256, "big")), "e": _b64u(numbers.e.to_bytes(3, "big"))}
    published = {"keys": [{**ours, "kid": "other", "n": _b64u(b"\x01" * 256)}, ours]}

    def fetch(_tenant, *, force_refresh=False):
        return published if force_refresh or before_refresh is None else before_refresh

    monkeypatch.setattr(sso_oidc, "_fetch_o365_jwks", fetch)
    return _make_signed_jwt(key, "k1", {
        "aud": "client", "exp": int(time.time()) + ends_in, "nonce": "nonce", "tid": tid,
        "iss": f"https://login.microsoftonline.com/{tid}/v2.0",
    })


def verify(token):
    return sso_oidc.verify_rs256_id_token(token, {"tenant_id": TENANT, "client_id": "client"}, "nonce")


def test_a_newly_published_key_is_the_one_used(monkeypatch):
    assert verify(signed(monkeypatch, before_refresh={"keys": []}))["aud"] == "client"


def test_a_token_that_ended_a_few_seconds_ago_allows_for_clocks_that_differ(monkeypatch):
    assert verify(signed(monkeypatch, ends_in=-10))["aud"] == "client"


def test_a_token_of_another_organization_is_refused(monkeypatch):
    with pytest.raises(ValueError, match="Tenant mismatch"):
        verify(signed(monkeypatch, tid=OTHER))


def test_a_token_with_something_added_to_it_is_refused(monkeypatch):
    with pytest.raises(jwt.InvalidTokenError):
        verify(signed(monkeypatch) + ".more")
