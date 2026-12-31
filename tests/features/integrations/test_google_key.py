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

"""Requests that need a utility account and its bills take the account first, so they cannot block each other forever."""
"""The Google key an administrator saves for the assistant and other Google services."""

import io
import json
import urllib.error

import pytest

from tests.support.payments import ok, sql
from tests.support.questions import agree

URL = "/api/integrations/google-cloud"


def _answers(monkeypatch, status, body=None):
    asked = []

    class Answer(io.BytesIO):
        pass

    def urlopen(request, timeout):
        asked.append(dict(request.header_items()).get("X-goog-api-key"))
        if status == 200:
            answer = Answer(b"{}")
            answer.status = 200
            return answer
        if status is None:
            raise urllib.error.URLError("no network")
        raise urllib.error.HTTPError(request.full_url, status, "no", {}, io.BytesIO(json.dumps(body or {}).encode()))

    monkeypatch.setattr("app.integrations.google_cloud.urllib.request.urlopen", urlopen)
    return asked


def _in_use():
    """The key saved and switched on."""
    from app.credentials.crypto import decrypt_secret

    row = sql("SELECT api_key FROM core_integrations WHERE provider = 'google_cloud' AND enabled")
    return decrypt_secret(row[0]) if row and row[0] else None


def test_a_key_is_checked_with_google_and_never_shown_again(admin_client, monkeypatch):
    asked = _answers(monkeypatch, 200)
    saved = ok(admin_client.put(URL, json={"api_key": " key-123456789 ", "project_id": "city", "enabled": True}))
    assert asked == ["key-123456789"]
    assert _in_use() == "key-123456789"
    assert saved["enabled"] and saved["project_id"] == "city" and saved["validated_at"]
    assert "key-12345" not in json.dumps(saved) + admin_client.get(URL).text


def test_a_key_google_refuses_does_not_replace_the_one_in_use(admin_client, monkeypatch):
    _answers(monkeypatch, 200)
    ok(admin_client.put(URL, json={"api_key": "good", "enabled": True}))
    for status, body in ((400, {"error": {"message": "API key not valid"}}), (403, {}), (None, None)):
        _answers(monkeypatch, status, body)
        assert admin_client.put(URL, json={"api_key": "bad"}).status_code == 400
        assert _in_use() == "good"


@pytest.mark.parametrize("error", [{"details": [{"reason": "API_KEY_SERVICE_BLOCKED"}]}, {"message": "Permission denied on the service"}])
def test_a_key_limited_to_other_google_services_is_accepted(admin_client, monkeypatch, error):
    _answers(monkeypatch, 403, {"error": error})
    ok(admin_client.put(URL, json={"api_key": "limited", "enabled": True}))
    assert _in_use() == "limited"


def test_other_settings_can_change_without_sending_the_key_again(admin_client, monkeypatch):
    assert admin_client.put(URL, json={"enabled": True}).status_code == 400  # there is no key yet
    asked = _answers(monkeypatch, 200)
    checked = ok(admin_client.put(URL, json={"api_key": "good", "enabled": True}))["validated_at"]
    changed = ok(admin_client.put(URL, json={"project_id": "other"}))
    assert (changed["project_id"], changed["enabled"], changed["validated_at"], len(asked)) == ("other", True, checked, 1)
    ok(admin_client.put(URL, json={"enabled": False}))
    assert _in_use() is None
    ok(admin_client.put(URL, json={"enabled": True}))
    assert _in_use() == "good"


def test_a_key_saved_unchecked_says_so_and_an_empty_one_turns_the_service_off(admin_client, monkeypatch):
    asked = _answers(monkeypatch, 200)
    saved = ok(admin_client.put(URL, json={"api_key": "later", "enabled": True, "validate_key": False}))
    assert saved["validated_at"] is None and asked == []
    assert ok(agree(admin_client, "PUT", URL, json={"api_key": "", "enabled": False}))["enabled"] is False
    assert _in_use() is None
    assert sql("SELECT api_key FROM core_integrations WHERE provider = 'google_cloud'") == ("",)
