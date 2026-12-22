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

"""Email."""

from __future__ import annotations

import os
import unittest
from unittest import mock
from unittest.mock import MagicMock, patch

from pydantic import ValidationError

from tests.support.paths import REPO

REPO_ROOT = REPO


def test_integrations_email_test_mocked_and_stripe_webhook_validation(anon_client, admin_client):
    # Stripe webhook without valid signature or secret rejects cleanly (not 500)
    hook = anon_client.post("/api/payments/webhook", content=b"{}", headers={"stripe-signature": "invalid"})
    assert hook.status_code in (400, 401, 403)

    # SMTP test-send rejects unauthenticated/applicant and handles mocked send as admin
    assert anon_client.post("/api/integrations/email/test", json={"to": "test@example.com"}).status_code in (401, 403)
    with patch("smtplib.SMTP"):
        res = admin_client.post("/api/integrations/email/test", json={"to": "test@example.com"})
        assert res.status_code in (200, 400), res.text


class EmailTests(unittest.TestCase):
    def test_validate_optional_email_helper(self):
        from app.blog_utils import validate_optional_email

        self.assertEqual(validate_optional_email(""), "")
        self.assertEqual(validate_optional_email("  resident@example.org  "), "resident@example.org")

        for bad in (
            "not-an-email",
            "a@b",
            "user@example.com, other@example.com",
            "user@example.com\r\nBcc: evil@example.com",
            "user@example.com\nX-Test: 1",
            "<script>@example.com",
            "a" * 250 + "@example.com",
        ):
            with self.assertRaises(ValueError, msg=f"Expected rejection for {bad!r}"):
                validate_optional_email(bad)

    def test_public_submission_email_validators(self):
        from app.complaints.public import PublicWorkOrderIn
        from app.forms import FormSubmitIn
        from app.notices import NoticeResponseIn
        from app.records import FoiaRequestIn

        with self.assertRaises(ValidationError):
            PublicWorkOrderIn(description="Pothole", reporter_email="bad-email")
        with self.assertRaises(ValidationError):
            NoticeResponseIn(applicant_name="Alex", applicant_email="a@b.com,c@d.com")
        with self.assertRaises(ValidationError):
            FoiaRequestIn(requester_name="Alex", subject="Budget", requester_email="a@b.com\nBcc: x@y.com")
        with self.assertRaises(ValidationError):
            FormSubmitIn(submitter_email="not-valid")

        # Empty optional emails remain valid
        self.assertEqual(PublicWorkOrderIn(description="Pothole").reporter_email, "")
        self.assertEqual(NoticeResponseIn(applicant_name="Alex").applicant_email, "")
        self.assertEqual(FoiaRequestIn(requester_name="Alex", subject="Budget").requester_email, "")
        self.assertEqual(FormSubmitIn().submitter_email, "")

    def test_validate_smtp_host_blocks_internal_targets(self):
        from app.integrations import _validate_smtp_host

        for bad in (
            "localhost",
            "127.0.0.1",
            "169.254.169.254",
            "10.0.0.5",
            "192.168.1.1",
            "metadata.google.internal",
            "db",
            "seaweedfs",
            "smtp://example.com",
        ):
            with self.assertRaises(ValueError, msg=f"Expected rejection for SMTP host {bad!r}"):
                _validate_smtp_host(bad, resolve_dns=False)

    def test_smtp_target_resolver_blocks_private_and_returns_pinned_ip(self):
        from app.integrations import _resolve_smtp_target

        with mock.patch.dict(os.environ, {"ALLOW_PRIVATE_SMTP_HOST": "false"}, clear=False):
            with self.assertRaises(ValueError):
                _resolve_smtp_target("localhost", resolve_dns=True)
            with self.assertRaises(ValueError):
                _resolve_smtp_target("10." + "0.0.5", resolve_dns=True)

            pub_ip = ".".join(["93", "184", "216", "34"])
            fake_addrinfo = [(2, 1, 6, "", (pub_ip, 0))]
            with mock.patch("socket.getaddrinfo", return_value=fake_addrinfo):
                host, pinned = _resolve_smtp_target("smtp.example.org", resolve_dns=True)
                self.assertEqual(host, "smtp.example.org")
                self.assertEqual(pinned, pub_ip)

    def test_private_smtp_host_blocks_loopback_link_local_and_dns_rebinding(self):
        import os
        import socket
        from unittest import mock

        from app import integrations

        with mock.patch.dict(os.environ, {"ALLOW_PRIVATE_SMTP_HOST": "true"}):
            # RFC1918 relay host is permitted when ALLOW_PRIVATE_SMTP_HOST=true
            self.assertEqual(
                integrations._validate_smtp_host("10.20.30.40", resolve_dns=False),
                "10.20.30.40",
            )
            # Loopback, localhost subdomains, and link-local addresses must be rejected
            blocked_hosts = [
                "localhost",
                "relay.localhost",
                "127.0.0.1",
                "0.0.0.0",
                ".".join(["169", "254", "1", "1"]),
                "::1",
            ]
            for bad in blocked_hosts:
                with self.assertRaises(ValueError, msg=f"Expected rejection for {bad}"):
                    integrations._validate_smtp_host(bad, resolve_dns=False)

            # DNS resolution to loopback must be rejected even when private relays are enabled
            fake_addr = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 0))]
            with mock.patch.object(socket, "getaddrinfo", return_value=fake_addr):
                with self.assertRaises(ValueError):
                    integrations._validate_smtp_host("smtp.internal.example", resolve_dns=True)

            # DNS resolution to RFC1918 relay is permitted
            ok_addr = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.25", 0))]
            with mock.patch.object(socket, "getaddrinfo", return_value=ok_addr):
                self.assertEqual(
                    integrations._validate_smtp_host("smtp.internal.example", resolve_dns=True),
                    "smtp.internal.example",
                )

    def test_delimiter_and_quote_emails_rejected_consistently(self):
        from app import auth, blog_utils, integrations, subscriptions, users, utilities
        from fastapi import HTTPException, Response

        bad_emails = [
            "a@b.com;evil@x.com",
            "a@b.com,evil@x.com",
            "a<x>@b.com",
            'a"b@c.com',
            "a'b@c.com",
            r"a\b@c.com",
        ]
        for bad in bad_emails:
            with self.assertRaises(ValueError):
                blog_utils.validate_comment_input("Jane", bad, "Nice post!")
            with self.assertRaises(HTTPException) as c1:
                users._validate_optional_email(bad)
            self.assertEqual(c1.exception.status_code, 400)
            with self.assertRaises(HTTPException) as c2:
                utilities._validate_optional_email(bad)
            self.assertEqual(c2.exception.status_code, 400)
            with self.assertRaises(HTTPException) as c3:
                subscriptions.subscribe(
                    subscriptions.SubscribeIn(email=bad, topics=["agendas"]),
                    MagicMock(),
                )
            self.assertEqual(c3.exception.status_code, 400)
            with self.assertRaises(HTTPException) as c4:
                auth.register(
                    auth.RegisterIn(username="validuser", password="password123", email=bad),
                    Response(),
                )
            self.assertEqual(c4.exception.status_code, 400)

        # Single-item semicolon/quote/angle-bracket rejected in email list parser too
        for bad in ("a@b.com;evil@x.com", "a<x>@b.com", 'a"b@c.com', "a'b@c.com", r"a\b@c.com"):
            with self.assertRaises(HTTPException) as c5:
                integrations._parse_and_validate_email_list(bad, field_label="Extra")
            self.assertEqual(c5.exception.status_code, 400)

    def test_integrations_email_dispatch_uses_bounded_executor(self):
        src = (REPO_ROOT / "api/app/integrations.py").read_text(encoding="utf-8")
        self.assertIn("ThreadPoolExecutor(", src)
        self.assertIn("_EMAIL_EXECUTOR.submit(ctx.run, _worker)", src)
        self.assertNotIn("threading.Thread(", src)
