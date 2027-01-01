#!/usr/bin/env python3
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

"""Render a branded DocketHall HTML email preview from an .eml file or built-in sample.

Examples:
  python3 scripts/preview_email.py --eml /path/to/message.eml --out /tmp/preview.html
  python3 scripts/preview_email.py --sample reset --base-url http://localhost:8080 --out /tmp/reset.html
  python3 scripts/preview_email.py --sample bill --base-url http://localhost:8080 --local
"""
from __future__ import annotations

import argparse
import base64
import email
import email.policy
import json
import sys
import tempfile
import types
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API_DIR = ROOT / "api"

SAMPLES = {
    "spot": {
        "subject": "[City of Birchwood] Pay by 10 Jan 2027 to keep your spot: SPT-2026-DEMO",
        "body": (
            "Ash Beach #6\n"
            "Please pay $40.00 by 10 Jan 2027, or the spot goes back on sale.\n\n"
            "PAY ONLINE NOW\n"
            "Open this link to pay online:\n"
            "https://secure.cpteller.com/terminal/portal/?Amount=40.00&Account=~SPT-2026-DEMO\n\n"
            "Or pay another way:\n"
            "Deliver your $40 check to City Hall during office hours.\n\n"
            "Reference number: SPT-2026-DEMO"
        ),
        "action_label": "Pay $40.00 Online Now",
        "action_url": "https://secure.cpteller.com/terminal/portal/?Amount=40.00&Account=~SPT-2026-DEMO",
    },
    "bill": {
        "subject": "[City of Birchwood] New Utility Statement — UTIL-2026-1042",
        "body": (
            "Hello Resident,\n\n"
            "A municipal statement (UTIL-2026-1042) for $84.50 has been issued (Q4 Water & Sewer). "
            "Due date: January 31, 2027.\n\n"
            "Open it online: https://city.example.gov/#pay?ref=UTIL-2026-1042"
        ),
        "action_label": "Pay $84.50 Online",
        "action_url": "https://city.example.gov/#pay?ref=UTIL-2026-1042",
    },
    "reset": {
        "subject": "[City of Birchwood] Password Reset Request",
        "body": (
            "Hello Ryan,\n\n"
            "A password reset was requested for your account.\n"
            "Open this link within 30 minutes to set a new password:\n"
            "https://city.example.gov/#reset=example-one-time-token\n\n"
            "If you did not request this, you can safely ignore this email."
        ),
        "action_label": "Reset Password",
        "action_url": "https://city.example.gov/#reset=example-one-time-token",
    },
    "receipt": {
        "subject": "[City of Birchwood] Payment receipt: bill UTIL-2026-1042",
        "body": (
            "We received your payment of $84.50 by check for bill UTIL-2026-1042. "
            "It was recorded on December 27, 2026.\n\n"
            "Keep this email as your receipt."
        ),
        "action_label": "",
        "action_url": "",
    },
}

DEFAULT_BRANDING = {
    "city_title": "City of Birchwood",
    "has_city_logo": False,
    "office_address": "207 Birchwood Ave.\nBirchwood Village, MN 55110",
    "office_phone": "651-426-3403",
    "footer_text": "",
    "theme_primary": "#2d4a2d",
    "theme_secondary": "#4a7c59",
    "theme_tint": "#e8f0e8",
    "theme_bg": "#f4f7f4",
    "theme_surface": "#ffffff",
    "theme_header_bg": "#ffffff",
}


def _load_renderer():
    """Import render_email_html directly without requiring FastAPI/DB deps locally."""
    try:
        sys.path.insert(0, str(API_DIR))
        from app.messages.email_layout import render_email_html
        return render_email_html
    except ModuleNotFoundError:
        app_pkg = types.ModuleType("app")
        app_pkg.__path__ = [str(API_DIR / "app")]
        sys.modules["app"] = app_pkg
        tenancy = types.ModuleType("app.tenancy")
        tenancy.is_multi_tenant = lambda: False
        tenancy.resolve_tenant_base_url = lambda: ""
        sys.modules["app.tenancy"] = tenancy
        env = types.ModuleType("app.env")
        env.settings = types.SimpleNamespace(app_base_url="")
        sys.modules["app.env"] = env
        ss = types.ModuleType("app.site_settings")
        ss.__path__ = [str(API_DIR / "app" / "site_settings")]
        sys.modules["app.site_settings"] = ss
        sq = types.ModuleType("app.site_settings.queries")
        sq.DEFAULT_THEME_COLORS = {
            "theme_primary": "#2563eb",
            "theme_secondary": "#1d4ed8",
            "theme_tint": "#e6f0ff",
            "theme_bg": "#f3f5f8",
            "theme_surface": "#ffffff",
            "theme_header_bg": "#ffffff",
            "theme_footer_bg": "",
        }
        sys.modules["app.site_settings.queries"] = sq
        from app.messages.email_layout import render_email_html
        return render_email_html


def _load_branding(base_url: str) -> dict:
    try:
        url = f"{base_url.rstrip('/')}/api/branding"
        with urllib.request.urlopen(url, timeout=3) as resp:
            return json.loads(resp.read())
    except Exception:
        return dict(DEFAULT_BRANDING)


def _load_eml(path: Path) -> tuple[str, str]:
    with path.open("rb") as f:
        msg = email.message_from_binary_file(f, policy=email.policy.default)
    subject = str(msg["Subject"] or "")
    plain = msg.get_body(preferencelist=("plain",))
    body = plain.get_content() if plain else str(msg.get_content() or "")
    return subject, body


def main() -> int:
    parser = argparse.ArgumentParser(description="Preview DocketHall HTML email layout.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--eml", type=Path, help="Path to an .eml file to render.")
    group.add_argument("--sample", choices=sorted(SAMPLES), help="Built-in sample email to render.")
    parser.add_argument("--base-url", default="http://localhost:8080", help="City portal base URL.")
    parser.add_argument("--out", type=Path, help="Output HTML file path.")
    parser.add_argument(
        "--local",
        action="store_true",
        help="Inline web/public/dockethall-logo.png as a data URI for local viewing before web/dist is rebuilt.",
    )
    args = parser.parse_args()

    render_email_html = _load_renderer()
    branding = _load_branding(args.base_url)

    action_label = ""
    action_url = ""
    if args.eml:
        subject, body = _load_eml(args.eml)
    else:
        sample = SAMPLES[args.sample]
        subject = sample["subject"]
        body = sample["body"]
        action_label = sample["action_label"]
        action_url = sample["action_url"]

    html_out = render_email_html(
        body,
        subject=subject,
        branding=branding,
        base_url=args.base_url,
        action_label=action_label,
        action_url=action_url,
    )

    if args.local:
        logo_path = ROOT / "web" / "public" / "dockethall-logo.png"
        if logo_path.exists():
            data_uri = "data:image/png;base64," + base64.b64encode(logo_path.read_bytes()).decode("ascii")
            html_out = html_out.replace(f"{args.base_url.rstrip('/')}/dockethall-logo.png", data_uri)

    out_path = args.out or (Path(tempfile.gettempdir()) / f"dockethall-email-preview-{args.sample or 'eml'}.html")
    out_path.write_text(html_out, encoding="utf-8")
    print(f"Wrote {out_path} ({len(html_out)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
