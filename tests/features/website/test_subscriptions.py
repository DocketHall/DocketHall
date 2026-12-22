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

"""Subscriptions."""

from __future__ import annotations

import unittest

from fastapi import HTTPException

from tests.support.paths import REPO

REPO_ROOT = REPO


def test_relative_url_sanitization_and_bulletin_bounds(admin_client, anon_client):
    # Notices reject backslashes, %5c, and control characters
    for bad_url in ("/\\evil.example", "/%5cevil.example", "/ok\r\nX-Test: 1"):
        r = admin_client.post(
            "/api/notices",
            json={"title": "Test Notice", "category": "news", "attachment_url": bad_url},
        )
        assert r.status_code == 400, f"Expected 400 for notice url {bad_url!r}, got {r.status_code}"

    # Quick links reject backslashes, %5c, and control characters
    for bad_url in ("/\\evil.example", "/%5cevil.example", "/ok\n"):
        r = admin_client.post(
            "/api/pages/quick-links",
            json={"label": "Bad Link", "url": bad_url},
        )
        assert r.status_code == 400, f"Expected 400 for quick link {bad_url!r}, got {r.status_code}"

    # Bulletins reject unsafe link_path schemes/backslashes and oversized subjects
    r_js = admin_client.post(
        "/api/subscriptions/bulletin",
        json={"topic": "all", "subject": "Update", "body": "Hello", "link_path": "javascript:alert(1)"},
    )
    assert r_js.status_code == 400
    r_bs = admin_client.post(
        "/api/subscriptions/bulletin",
        json={"topic": "all", "subject": "Update", "body": "Hello", "link_path": "/\\evil.example"},
    )
    assert r_bs.status_code == 400
    r_long = admin_client.post(
        "/api/subscriptions/bulletin",
        json={"topic": "all", "subject": "S" * 201, "body": "Hello"},
    )
    assert r_long.status_code == 422

    # Share-card canonical link strips backslashes
    sc = anon_client.get("/api/public/share-card", params={"path": "/\\evil.example"})
    assert sc.status_code == 200
    assert "\\evil.example" not in sc.text


class SubscriptionsTests(unittest.TestCase):
    def _read(self, rel_path: str) -> str:
        return (REPO_ROOT / rel_path).read_text(encoding="utf-8")

    def test_subscriptions_throttle_confirm_email_gate_demo_and_block_unverified_sms(self):
        """Subscriptions must throttle confirmation emails, block demo dispatch, and never enable unverified SMS."""
        src = self._read("api/app/subscriptions.py")
        self.assertIn("if topic not in _VALID_TOPIC_IDS or is_demo_mode():", src)
        self.assertIn("sms_enabled = False", src)
        self.assertIn("check_public_confirm_email_rate_limit(email)", src)
        self.assertIn("smtp = None if is_demo_mode() else _get_smtp_config(conn)", src)


class Subscriptions2Tests(unittest.TestCase):
    def test_delete_subscriber_blocked_in_demo_mode(self) -> None:
        import os
        from unittest import mock

        from app.subscriptions import delete_subscriber

        with mock.patch.dict(os.environ, {"DEMO_MODE": "true"}, clear=False):
            with self.assertRaises(HTTPException) as ctx:
                delete_subscriber(1, user={"username": "admin"})
            self.assertEqual(ctx.exception.status_code, 403)
