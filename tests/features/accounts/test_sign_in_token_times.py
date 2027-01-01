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


"""A Microsoft sign-in token counts only between its start and its end."""

import time

import jwt
import pytest

from tests.features.accounts.test_microsoft_sign_in import _b64u, _make_signed_jwt

TENANT = "11111111-1111-1111-1111-111111111111"


@pytest.mark.parametrize(("start", "end", "accepted"), [
    (-60, 300, True), (None, 300, True), (10, 300, True), (3600, 7200, False), (-7200, -3600, False),
    # The clocks may differ by half a minute.
    (-300, -15, True), (-300, -45, False), (45, 300, False),
])
def test_a_token_is_accepted_only_while_it_is_valid(api_client, monkeypatch, start, end, accepted):
    from app.sign_in import sso_oidc
    from cryptography.hazmat.primitives.asymmetric import rsa

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    numbers = key.public_key().public_numbers()
    monkeypatch.setattr(sso_oidc, "_fetch_o365_jwks", lambda *_a, **_k: {"keys": [
        {"kid": "k1", "n": _b64u(numbers.n.to_bytes(256, "big")), "e": _b64u(numbers.e.to_bytes(3, "big"))}]})
    now = int(time.time())
    claims = {"aud": "client", "exp": now + end, "nonce": "nonce", "tid": TENANT, "iss": f"https://login.microsoftonline.com/{TENANT}/v2.0"}
    if start is not None:
        claims["nbf"] = now + start

    def verify():
        return sso_oidc.verify_rs256_id_token(_make_signed_jwt(key, "k1", claims), {"tenant_id": TENANT, "client_id": "client"}, "nonce")

    if accepted:
        assert verify()["aud"] == "client"
    else:
        with pytest.raises((jwt.ExpiredSignatureError, jwt.ImmatureSignatureError)):
            verify()


def test_a_sign_in_that_microsoft_refused_clears_what_the_browser_kept(anon_client):
    from app.sign_in.sso import _STATE_COOKIE

    res = anon_client.get("/api/auth/o365/callback?error=access_denied", follow_redirects=False)
    assert res.status_code == 302
    assert res.headers["set-cookie"].startswith(f'{_STATE_COOKIE}=""')
    assert "Max-Age=0" in res.headers["set-cookie"]
