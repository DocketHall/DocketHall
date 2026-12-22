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

"""Utility mail."""

from __future__ import annotations

import ast
import asyncio
import hashlib
import hmac
import json
import time
import unittest
from contextlib import contextmanager
from unittest import mock
from unittest.mock import MagicMock, patch

from app import rate_limit

from tests.support.paths import REPO

REPO_ROOT = REPO

def _func_source(rel_path: str, func_name: str) -> str:
    src = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            return ast.get_source_segment(src, node) or ""
    raise AssertionError(f"{func_name} not found in {rel_path}")


def test_mail_webhook_requires_configured_secret(anon_client):
    res = anon_client.post(
        "/api/utilities/mail-webhook",
        json={"event_type": {"id": "letter.delivered"}, "body": {"id": "ltr_none"}},
    )
    assert res.status_code in (401, 403)


def test_mail_webhook_rate_limit_body_cap_and_uniform_error(anon_client, monkeypatch):
    # 1. Rate-limit rule exists for print-and-mail webhook
    rule = rate_limit.match_rate_limit_rule("POST", "/api/utilities/mail-webhook")
    assert rule is not None

    # 2. Oversized payload (> 1 MiB) is rejected with 413 before parsing
    big_payload = b"{" + (b"a" * (1024 * 1024 + 64)) + b"}"
    r_big = anon_client.post(
        "/api/utilities/mail-webhook",
        content=big_payload,
        headers={"Content-Type": "application/json"},
    )
    assert r_big.status_code == 413

    # 3. Unconfigured secret and wrong secret return identical 401 responses (no config probing)
    monkeypatch.setattr("app.utilities._load_print_mail_runtime", lambda _conn: (True, "lob", "", {}))
    monkeypatch.delenv("PRINT_MAIL_WEBHOOK_SECRET", raising=False)
    r_unconf = anon_client.post(
        "/api/utilities/mail-webhook",
        json={"event_type": {"id": "letter.delivered"}, "body": {"id": "ltr_1"}},
    )
    assert r_unconf.status_code == 401
    assert r_unconf.json()["detail"] == "Invalid webhook signature"

    monkeypatch.setenv("PRINT_MAIL_WEBHOOK_SECRET", "real-secret-123")
    r_bad = anon_client.post(
        "/api/utilities/mail-webhook",
        headers={"X-Webhook-Secret": "wrong-secret"},
        json={"event_type": {"id": "letter.delivered"}, "body": {"id": "ltr_1"}},
    )
    assert r_bad.status_code == 401
    assert r_bad.json()["detail"] == r_unconf.json()["detail"]


class UtilityMailTests(unittest.TestCase):
    def test_custom_webhook_requires_hmac_by_default_and_supports_opt_in_static(self):
        from app import utilities
        from fastapi import HTTPException

        secret = "test-mail-secret-123"
        body = json.dumps({"job_id": "", "status": "delivered"}).encode("utf-8")

        class _FakeRequest:
            def __init__(self, headers: dict[str, str], payload: bytes):
                self.headers = headers
                self._payload = payload

            async def stream(self):
                yield self._payload

        class _FakeConn:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        with (
            mock.patch.object(utilities.pool, "connection", return_value=_FakeConn()),
            mock.patch.object(utilities, "_load_print_mail_runtime", return_value=(True, "custom_webhook", "k", {"webhook_secret": secret})),
        ):
            req_static = _FakeRequest({"X-Webhook-Secret": secret}, body)
            with self.assertRaises(HTTPException) as ctx:
                asyncio.run(utilities.print_mail_webhook(req_static))
            self.assertEqual(ctx.exception.status_code, 401)

            ts = str(int(time.time()))
            sig = hmac.new(secret.encode("utf-8"), f"{ts}.".encode("utf-8") + body, hashlib.sha256).hexdigest()
            req_hmac = _FakeRequest({"X-Webhook-Signature": sig, "X-Webhook-Timestamp": ts}, body)
            res = asyncio.run(utilities.print_mail_webhook(req_hmac))
            self.assertTrue(res["ok"])

            old_ts = str(int(time.time()) - 600)
            old_sig = hmac.new(secret.encode("utf-8"), f"{old_ts}.".encode("utf-8") + body, hashlib.sha256).hexdigest()
            req_old = _FakeRequest({"X-Webhook-Signature": old_sig, "X-Webhook-Timestamp": old_ts}, body)
            with self.assertRaises(HTTPException) as ctx_old:
                asyncio.run(utilities.print_mail_webhook(req_old))
            self.assertEqual(ctx_old.exception.status_code, 401)

        with (
            mock.patch.object(utilities.pool, "connection", return_value=_FakeConn()),
            mock.patch.object(
                utilities,
                "_load_print_mail_runtime",
                return_value=(True, "custom_webhook", "k", {"webhook_secret": secret, "allow_static_webhook_secret": True}),
            ),
        ):
            req_static_ok = _FakeRequest({"X-Webhook-Secret": secret}, body)
            res_ok = asyncio.run(utilities.print_mail_webhook(req_static_ok))
            self.assertTrue(res_ok["ok"])

    def test_mail_utility_batch_atomic_claim_and_demo_guard_static(self):
        mail_src = _func_source("api/app/utilities.py", "mail_utility_batch")
        self.assertIn("require_not_demo_mode(", mail_src)
        self.assertIn("conn.transaction():", mail_src)
        self.assertIn("NOT IN ('sending', 'mailed', 'in_transit', 'delivered')", mail_src)
        self.assertIn("RETURNING id", mail_src)
        # Claim must occur before external print-mail dispatch
        self.assertLess(mail_src.index("mail_status = 'sending'"), mail_src.index("_send_letter_to_print_mail_api"))

        resolve_src = _func_source("api/app/utilities.py", "_resolve_bill_mailing_address")
        for st in ("sending", "mailed", "in_transit", "delivered"):
            self.assertIn(st, resolve_src)
        self.assertIn("already_mailed", resolve_src)

    def test_resolve_bill_mailing_address_skips_in_flight_or_mailed_status(self):
        from app import utilities

        conn = MagicMock()
        for st in ("sending", "mailed", "in_transit", "delivered"):
            addr, reason = utilities._resolve_bill_mailing_address(conn, {"mail_status": st})
            self.assertIsNone(addr)
            self.assertEqual(reason, "already_mailed")

    def test_mail_utility_batch_releases_conn_before_http_send(self):
        from app import utilities

        state = {"in_conn": False}
        fake_conn = MagicMock()

        @contextmanager
        def _fake_tx():
            yield fake_conn

        fake_conn.transaction.side_effect = _fake_tx

        def _exec(q, params=None):
            res = MagicMock()
            s = str(q)
            if "FROM municipal_bills" in s and "SELECT" in s:
                res.fetchall.return_value = [(1, "UTIL-0001")]
            elif "UPDATE municipal_bills SET mail_provider" in s and "RETURNING id" in s:
                res.fetchone.return_value = (1,)
            return res

        fake_conn.execute.side_effect = _exec

        @contextmanager
        def _fake_pool():
            state["in_conn"] = True
            try:
                yield fake_conn
            finally:
                state["in_conn"] = False

        def _fake_http(*args, **kwargs):
            self.assertFalse(state["in_conn"], "print-mail HTTP call must not hold a DB connection")
            return "ltr_123"

        with (
            patch.object(utilities, "require_not_demo_mode"),
            patch.object(utilities.pool, "connection", side_effect=_fake_pool),
            patch.object(utilities, "_load_print_mail_runtime", return_value=(True, "lob", "key", {})),
            patch.object(utilities, "_row_to_bill", return_value={"id": 1, "reference_number": "UTIL-0001"}),
            patch.object(utilities, "_resolve_bill_mailing_address", return_value=({"name": "A"}, "")),
            patch.object(utilities, "_render_utility_statement_pdf", return_value=b"%PDF-1.4"),
            patch.object(utilities, "_send_letter_to_print_mail_api", side_effect=_fake_http),
            patch.object(utilities, "record_audit"),
        ):
            res = utilities.mail_utility_batch("batch-1", user={"username": "staff"})
        self.assertEqual(res["sent_count"], 1)
