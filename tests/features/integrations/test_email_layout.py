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

"""Branded HTML email layout and multipart/From-name support."""

from __future__ import annotations

from email.message import EmailMessage
from unittest import mock

from app.messages import email_layout, mail_server

BIRCHWOOD_BRANDING = {
    "city_title": "City of Birchwood",
    "has_city_logo": True,
    "office_address": "207 Birchwood Ave.\nBirchwood Village, MN 55110",
    "office_phone": "651-426-3403",
    "footer_text": "",
    "city_website_url": "",
    "city_website_label": "",
    "theme_primary": "#2d4a2d",
    "theme_secondary": "#4a7c59",
    "theme_tint": "#e8f0e8",
    "theme_bg": "#f4f7f4",
    "theme_surface": "#ffffff",
    "theme_header_bg": "#ffffff",
}

SPOT_BODY = (
    "Ash Beach #6\n"
    "Please pay $40.00 by 10 Jan 2027, or the spot goes back on sale.\n\n"
    "PAY ONLINE NOW\n"
    "Open this link to pay:\n"
    "https://secure.cpteller.com/terminal/portal/?Amount=40.00&Account=~SPT-2026-ABC\n\n"
    "Or pay another way:\n"
    "Deliver your $40 check to City Hall.\n\n"
    "Reference number: SPT-2026-ABC\n\n"
    "City of Birchwood"
)


def test_render_email_html_includes_branding_button_ref_and_badge():
    out = email_layout.render_email_html(
        SPOT_BODY,
        subject="[City of Birchwood] Pay by 10 Jan 2027",
        branding=BIRCHWOOD_BRANDING,
        base_url="https://birchwood.dockethall.com/",
    )

    assert "https://birchwood.dockethall.com/api/branding/logo" in out
    assert 'height="58"' in out
    assert "https://birchwood.dockethall.com/dockethall-logo.png" in out
    assert "Powered by <strong" in out and "DocketHall</strong>" in out
    assert "border-radius:999px" in out
    assert "#2d4a2d" in out
    assert "#e8f0e8" in out
    assert "#f4f7f4" in out
    assert "Pay $40.00 Online Now" in out
    assert "SPT-2026-ABC" in out
    assert "207 Birchwood Ave." in out
    assert 'href="tel:6514263403"' in out
    # City name appears in header and footer, not duplicated as a plain trailing paragraph.
    assert out.count("City of Birchwood") >= 2
    assert ">City of Birchwood</p>" not in out


def test_render_email_html_escapes_content_and_rejects_bad_colors():
    out = email_layout.render_email_html(
        "<script>alert(1)</script>\n\njavascript:alert(2)",
        subject="<b>Subj</b>",
        branding={
            "city_title": "Test <City>",
            "has_city_logo": False,
            "theme_primary": "red;background:url(evil)",
            "theme_bg": "#fff",
        },
        base_url="javascript:alert(3)",
    )

    assert "<script>" not in out
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in out
    assert "&lt;City&gt;" in out
    assert "red;background" not in out
    assert "#2563eb" in out  # DEFAULT_THEME_COLORS fallback
    assert "api/branding/logo" not in out
    assert "dockethall-logo.png" not in out


def test_resolve_email_base_url_prefers_tenant_then_env_then_localhost():
    with (
        mock.patch.object(email_layout.tenancy, "is_multi_tenant", return_value=False),
        mock.patch.object(email_layout.env_settings, "app_base_url", ""),
    ):
        assert email_layout.resolve_email_base_url() == "http://localhost:8080"

    with (
        mock.patch.object(email_layout.tenancy, "is_multi_tenant", return_value=False),
        mock.patch.object(email_layout.env_settings, "app_base_url", "https://city.example.gov/"),
    ):
        assert email_layout.resolve_email_base_url() == "https://city.example.gov"

    with (
        mock.patch.object(email_layout.tenancy, "is_multi_tenant", return_value=True),
        mock.patch.object(email_layout.tenancy, "resolve_tenant_base_url", return_value="https://birchwood.dockethall.com/"),
    ):
        assert email_layout.resolve_email_base_url() == "https://birchwood.dockethall.com"


def test_send_smtp_mail_sets_friendly_from_and_html_alternative():
    sent: list[EmailMessage] = []

    class FakeSMTP:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def ehlo(self):
            pass

        def starttls(self, context=None):
            pass

        def login(self, user, pw):
            pass

        def send_message(self, msg):
            sent.append(msg)

    with (
        mock.patch.object(mail_server, "_resolve_smtp_target", return_value=("smtp.example.org", "93.184.216.34")),
        mock.patch.object(mail_server, "_PinnedSMTP", FakeSMTP),
    ):
        mail_server.send_smtp_mail(
            "smtp.example.org",
            587,
            "noreply@dockethall.com",
            "secret",
            ["resident@example.com"],
            "Hello",
            "Plain body",
            html_body="<p>HTML body</p>",
            sender_name="City of Birchwood",
        )
        mail_server.send_smtp_mail(
            "smtp.example.org",
            587,
            "noreply@dockethall.com",
            "secret",
            ["resident@example.com"],
            "Plain only",
            "Only text",
        )

    assert len(sent) == 2
    assert sent[0]["From"] == "City of Birchwood <noreply@dockethall.com>"
    assert sent[0].is_multipart()
    assert sent[0].get_body(preferencelist=("plain",)).get_content().strip() == "Plain body"
    assert sent[0].get_body(preferencelist=("html",)).get_content().strip() == "<p>HTML body</p>"

    assert sent[1]["From"] == "noreply@dockethall.com"
    assert not sent[1].is_multipart()


def test_render_email_html_supports_shared_explicit_cta_button():
    reset_url = "https://city.example.gov/#reset=token-123"
    out = email_layout.render_email_html(
        f"Hello Ryan,\n\nOpen this link to reset:\n{reset_url}\n\nIgnore if unexpected.",
        subject="[City of Birchwood] Password Reset Request",
        branding=BIRCHWOOD_BRANDING,
        base_url="https://birchwood.dockethall.com",
        action_label="Reset Password",
        action_url=reset_url,
    )
    assert "Reset Password" in out
    assert f'href="{reset_url}"' in out
    assert "Open this link to reset:" in out
    assert "Ignore if unexpected." in out

    # Explicit CTA appends cleanly even if the URL isn't inside the body text.
    out_appended = email_layout.render_email_html(
        "Your statement is ready.",
        branding=BIRCHWOOD_BRANDING,
        action_label="Pay $84.50 Online",
        action_url="https://city.example.gov/#pay?ref=UTIL-1",
    )
    assert "Pay $84.50 Online" in out_appended
    assert 'href="https://city.example.gov/#pay?ref=UTIL-1"' in out_appended

    # Unsafe action URLs are ignored.
    out_unsafe = email_layout.render_email_html(
        "Hello",
        branding=BIRCHWOOD_BRANDING,
        action_label="Click me",
        action_url="javascript:alert(1)",
    )
    assert "Click me" not in out_unsafe
    assert "javascript:" not in out_unsafe


def test_resolve_link_action_derives_default_cta_for_workspace_and_public_links():
    from app.messages import mail

    with mock.patch.object(mail, "email_base_url", return_value="https://city.example.gov"):
        body, label, url = mail._resolve_link_action(
            "Staff sent a message about your permit.",
            "/app#my-permits/42",
        )
        assert body == (
            "Staff sent a message about your permit.\n\n"
            "Open it online (sign-in required): https://city.example.gov/app#my-permits/42"
        )
        assert label == "Open Permit"
        assert url == "https://city.example.gov/app#my-permits/42"

        # Caller override wins for action label while preserving plain-text link.
        body_override, label_override, url_override = mail._resolve_link_action(
            "Please reply with the missing site plan.",
            "/app#my-permits/42",
            action_label="View Permit & Reply",
        )
        assert "Open it online (sign-in required): https://city.example.gov/app#my-permits/42" in body_override
        assert label_override == "View Permit & Reply"
        assert url_override == "https://city.example.gov/app#my-permits/42"

        # Staff route gets a staff-oriented label.
        _, staff_label, staff_url = mail._resolve_link_action(
            "Applicant replied.",
            "/app#permits-review/42",
        )
        assert staff_label == "Review Permit"
        assert staff_url == "https://city.example.gov/app#permits-review/42"

        # Public route does not say sign-in required.
        pub_body, pub_label, pub_url = mail._resolve_link_action(
            "Complaint update.",
            "/#complaints/CMP-100",
        )
        assert "Open it online: https://city.example.gov/#complaints/CMP-100" in pub_body
        assert "sign-in required" not in pub_body
        assert pub_label == "View Complaint"
        assert pub_url == "https://city.example.gov/#complaints/CMP-100"

    # When APP_BASE_URL is unset, no link or CTA is invented.
    with mock.patch.object(mail, "email_base_url", return_value=""):
        body_none, label_none, url_none = mail._resolve_link_action("Hello", "/app#my-permits/42")
        assert body_none == "Hello"
        assert label_none == ""
        assert url_none == ""


def test_render_email_html_converts_open_online_sign_in_line_into_clean_cta_note():
    url = "https://city.example.gov/app#my-permits/42"
    out = email_layout.render_email_html(
        f"Staff sent a message:\n\nMissing site plan.\n\nOpen it online (sign-in required): {url}",
        subject="[City of Birchwood] New Message on Permit P-42",
        branding=BIRCHWOOD_BRANDING,
        base_url="https://birchwood.dockethall.com",
        action_label="View Permit & Reply",
        action_url=url,
    )
    assert "View Permit &amp; Reply" in out
    assert f'href="{url}"' in out
    assert "Sign in required to open this page." in out
    assert "Open it online (sign-in required):" not in out

