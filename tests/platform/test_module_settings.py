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

"""Turning parts of the site on and off is for administrators, and each change is in the audit log."""

import pytest

from app import registry
from tests.support.integrations import audits, staff
from tests.support.payments import ok

PERMITS, PRESET = "/api/modules/admin/permits", "/api/modules/admin/preset"


@pytest.mark.parametrize(("method", "path", "body"), [
    ("GET", "/api/modules/admin", None), ("GET", "/api/modules/admin/presets", None),
    ("PATCH", PERMITS, {"enabled": False}), ("POST", PRESET, {"preset": "full"}),
])
def test_only_administrators_reach_them(admin_client, method, path, body):
    assert staff("settings.manage", "permits.manage").request(method, path, json=body).status_code == 403
    ok(admin_client.request(method, path, json=body))


def test_each_change_is_logged(admin_client):
    ok(admin_client.patch(PERMITS, json={"enabled": False}))
    ok(admin_client.patch(PERMITS, json={"enabled": True, "features": {"inspections": False, "no_such_feature": True}}))
    ok(admin_client.post(PRESET, json={"preset": "full"}))
    assert audits("module.") == [
        ("admin", "module.disabled", "modules", "permits"),
        ("admin", "module.enabled", "modules", "permits"),
        ("admin", "module.features_updated", "modules", "permits"),
        ("admin", "module.preset_applied", "modules", "full"),
    ]


def _communications_feature_keys(admin_client) -> set[str]:
    comms = next(m for m in ok(admin_client.get("/api/modules/admin")) if m["id"] == "communications")
    return {f["key"] for f in comms["features"]}


def test_experimental_features_are_hidden_unless_enabled(admin_client, monkeypatch):
    monkeypatch.delenv("ENABLE_EXPERIMENTAL_FEATURES", raising=False)
    assert "newsletters" not in _communications_feature_keys(admin_client)
    res = admin_client.patch("/api/modules/admin/communications", json={"features": {"newsletters": True}})
    assert res.status_code == 403
    ok(admin_client.post(PRESET, json={"preset": "full"}))
    assert registry.is_feature_enabled("communications", "newsletters") is False

    monkeypatch.setenv("ENABLE_EXPERIMENTAL_FEATURES", "true")
    assert "newsletters" in _communications_feature_keys(admin_client)
    ok(admin_client.patch("/api/modules/admin/communications", json={"features": {"newsletters": True}}))
    assert registry.is_feature_enabled("communications", "newsletters") is True

    monkeypatch.setenv("ENABLE_EXPERIMENTAL_FEATURES", "false")
    assert "newsletters" not in _communications_feature_keys(admin_client)
    assert registry.is_feature_enabled("communications", "newsletters") is False
