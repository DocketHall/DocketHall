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

"""Tests for weekly digest HTML/text rendering and Mailchimp CSV parsing."""

from __future__ import annotations

from app.subscriptions import newsletter_digest_layout

BIRCHWOOD_BRANDING = {
    "city_title": "City of Birchwood",
    "has_city_logo": True,
    "office_address": "207 Birchwood Ave.\nBirchwood Village, MN 55110",
    "office_phone": "651-426-3403",
    "theme_primary": "#2d4a2d",
    "theme_secondary": "#4a7c59",
    "theme_tint": "#e8f0e8",
    "theme_bg": "#f4f7f4",
    "theme_surface": "#ffffff",
    "theme_header_bg": "#ffffff",
}

SECTIONS = [
    {
        "kind": "announcements",
        "heading": "Announcements",
        "items": [{"title": "Holiday Office Hours", "body": "Closed Friday, Dec 25."}],
    },
    {
        "kind": "events",
        "heading": "Events",
        "items": [{
            "title": "Full Moon Hike",
            "when": "Wednesday, Dec 23 — 6:00 PM",
            "location": "Lake Elmo Park Reserve",
            "body": "Park vehicle permit ($7/daily) required.",
        }],
    },
    {
        "kind": "meetings",
        "heading": "Meetings at City Hall",
        "items": [
            {"when": "Dec 16", "title": "Special City Council Meeting", "status": "rescheduled", "body": "From Dec 17"},
            {"when": "Dec 22", "title": "Planning Commission Meeting", "status": "cancelled", "body": ""},
        ],
    },
    {
        "kind": "note",
        "heading": "Did You Know?",
        "items": [{"body": "In 1940, Birchwood had 91 residents."}],
    },
]


def test_render_digest_html_reuses_shell_and_renders_all_sections():
    out = newsletter_digest_layout.render_digest_html(
        subject="Village Announcements and Meetings for 12/20 to 12/26",
        subtitle="Weekly Announcements & Meetings · Dec 20–26, 2026",
        sections=SECTIONS,
        branding=BIRCHWOOD_BRANDING,
        base_url="https://birchwood.dockethall.com",
        archive_url="https://birchwood.dockethall.com/bulletins/2026-12-20",
        unsubscribe_url="https://birchwood.dockethall.com/api/subscriptions/unsubscribe?token=abc",
        prefs_url="https://birchwood.dockethall.com/subscriptions",
    )
    assert "View this email in your browser" in out
    assert "https://birchwood.dockethall.com/api/branding/logo" in out
    assert "https://birchwood.dockethall.com/dockethall-logo.png" in out
    assert "Powered by <strong" in out and "DocketHall</strong>" in out
    assert "Holiday Office Hours" in out
    assert "Full Moon Hike" in out
    assert "$7/daily" in out
    assert "Rescheduled" in out
    assert "Cancelled" in out
    assert "Did You Know?" in out
    assert "Update preferences" in out
    assert "Unsubscribe" in out
    assert "View archive" in out


def test_render_digest_text_includes_status_and_links():
    text = newsletter_digest_layout.render_digest_text(
        subject="Weekly Update",
        subtitle="Dec 20–26, 2026",
        sections=SECTIONS,
        archive_url="https://birchwood.dockethall.com/bulletins/2026-12-20",
        unsubscribe_url="https://birchwood.dockethall.com/api/subscriptions/unsubscribe?token=abc",
    )
    assert "Weekly Update" in text
    assert "[CANCELLED] Dec 22 — Planning Commission Meeting" in text
    assert "[RESCHEDULED] Dec 16 — Special City Council Meeting" in text
    assert "Unsubscribe:" in text
