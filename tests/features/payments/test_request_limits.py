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
"""Limits on what strangers may send, and who may test a Google key."""

import pytest
from fastapi import HTTPException

from tests.support.payments import clerk


@pytest.mark.parametrize(("method", "path", "limit"), [
    ("GET", "/api/permits/public/lookup", 60), ("GET", "/api/permits/public/verify", 60),
    ("GET", "/api/public/search", 60), ("POST", "/api/utilities/accounts/apply", 15),
])
def test_a_stranger_can_only_ask_so_often(anon_client, monkeypatch, method, path, limit):
    from app.limits import rate_limit

    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    monkeypatch.setattr(rate_limit, "rate_limiter", rate_limit.SlidingWindowLimiter())
    answers = [anon_client.request(method, path).status_code for _ in range(limit + 1)]
    assert 429 not in answers[:-1]
    assert answers[-1] == 429


@pytest.mark.parametrize(("path", "field", "most"), [
    ("login", "next", 512), ("callback", "code", 4096), ("callback", "state", 256), ("callback", "error", 128),
])
def test_sign_in_links_have_a_limited_length(anon_client, path, field, most):
    url = f"/api/auth/o365/{path}"
    assert anon_client.get(url, params={field: "x" * (most + 1)}, follow_redirects=False).status_code == 422
    assert anon_client.get(url, params={field: "x" * most}, follow_redirects=False).status_code in (302, 400)


def test_only_whoever_runs_the_server_can_test_a_google_key(admin_client, monkeypatch):
    from app.integrations import google_cloud
    from app.auth import sessions as auth_sessions

    tested = []
    monkeypatch.setattr(google_cloud, "_validate_google_api_key", lambda key: tested.append(key) or (True, "ok"))
    url, body = "/api/integrations/google-cloud/validate", {"api_key": "key-1"}
    assert clerk("settings.manage").post(url, json=body).status_code == 403
    with monkeypatch.context() as hosted:
        hosted.setattr(auth_sessions, "is_managed_hosting", lambda: True)
        assert admin_client.post(url, json=body).status_code == 403
    with monkeypatch.context() as demo:
        demo.setenv("DEMO_MODE", "true")
        assert admin_client.post(url, json=body).status_code == 403
        with pytest.raises(HTTPException) as refused:  # also without the site-wide demo guard in front
            google_cloud.validate_google_cloud_key(google_cloud.GoogleCloudValidateIn(**body), admin={"username": "admin"})
        assert refused.value.status_code == 403
    assert tested == []
    assert admin_client.post(url, json=body).status_code == 200
    assert tested == ["key-1"]
