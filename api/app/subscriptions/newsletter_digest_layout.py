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

"""HTML and plain-text layout for city weekly digests, reusing email_layout's branded shell."""
from __future__ import annotations

import html

from ..answers import csv_utils
from ..messages import email_layout
from ..values.email_addresses import validate_optional_email

_STATUS_BADGES = {
    "cancelled": ("Cancelled", "#fee2e2", "#991b1b"),
    "rescheduled": ("Rescheduled", "#fef3c7", "#92400e"),
    "special": ("Special Meeting", "#dbeafe", "#1e40af"),
}


def _digest_section_heading(title: str, *, secondary: str, tint: str) -> str:
    return (
        f'<h2 style="margin:22px 0 12px;padding-bottom:6px;border-bottom:2px solid {tint};'
        f'font-size:13px;font-weight:700;letter-spacing:0.08em;text-transform:uppercase;color:{secondary};">'
        f"{html.escape(title)}</h2>"
    )


def _render_digest_section(section: dict, *, primary: str, secondary: str, tint: str) -> str:
    kind = str(section.get("kind") or "announcements").lower()
    heading = str(section.get("heading") or kind.title())
    items = [it for it in (section.get("items") or []) if isinstance(it, dict)]
    if not items:
        return ""
    out = [_digest_section_heading(heading, secondary=secondary, tint=tint)]
    if kind == "events":
        for item in items:
            title = html.escape(str(item.get("title") or ""))
            when = html.escape(str(item.get("when") or ""))
            where = html.escape(str(item.get("location") or ""))
            body = email_layout._linkify_escaped(str(item.get("body") or ""), primary)
            meta = (
                (f'<div style="font-size:13px;font-weight:600;color:#334e68;margin-bottom:2px;">{when}</div>' if when else "")
                + (f'<div style="font-size:13px;color:#52606d;margin-bottom:8px;">{where}</div>' if where else "")
            )
            out.append(
                f'<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" '
                f'style="margin-bottom:12px;background-color:{tint};border-left:4px solid {secondary};border-radius:6px;">'
                f'<tr><td style="padding:14px 16px;">'
                f'<div style="font-size:16px;font-weight:700;color:{primary};margin-bottom:4px;">{title}</div>'
                f"{meta}"
                f'<p style="margin:0;font-size:14px;line-height:1.5;color:#1f2933;">{body}</p>'
                "</td></tr></table>"
            )
    elif kind == "meetings":
        rows = []
        for idx, item in enumerate(items):
            status_key = str(item.get("status") or "").lower()
            badge_html = ""
            if status_key in _STATUS_BADGES:
                label, bg_col, fg_col = _STATUS_BADGES[status_key]
                badge_html = (
                    f'<span style="display:inline-block;padding:2px 8px;border-radius:999px;'
                    f'background-color:{bg_col};color:{fg_col};font-size:11px;font-weight:700;'
                    f'letter-spacing:0.04em;text-transform:uppercase;vertical-align:middle;margin-right:6px;">'
                    f"{html.escape(label)}</span>"
                )
            when = html.escape(str(item.get("when") or ""))
            title = html.escape(str(item.get("title") or ""))
            note = html.escape(str(item.get("body") or ""))
            note_html = f'<div style="font-size:12px;color:#52606d;margin-top:2px;">{note}</div>' if note else ""
            border = "border-bottom:1px solid #e2e8f0;" if idx < len(items) - 1 else ""
            rows.append(
                f'<tr><td style="padding:10px 0;{border}font-size:14px;line-height:1.45;color:#1f2933;">'
                f"{badge_html}"
                f"{f'<strong>{when}</strong> &mdash; ' if when else ''}{title}"
                f"{note_html}"
                "</td></tr>"
            )
        out.append(
            '<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" '
            f'style="border-collapse:collapse;">{"".join(rows)}</table>'
        )
    elif kind == "note":
        for item in items:
            body = email_layout._linkify_escaped(str(item.get("body") or ""), primary)
            out.append(
                '<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" '
                'style="margin-bottom:10px;background-color:#fafcfb;border:1px solid #d9e2ec;border-radius:6px;">'
                f'<tr><td style="padding:14px 16px;font-size:14px;line-height:1.55;color:#334e68;">{body}</td></tr></table>'
            )
    else:
        for item in items:
            title = html.escape(str(item.get("title") or ""))
            body = email_layout._linkify_escaped(str(item.get("body") or ""), primary)
            link = email_layout._safe_http_url(item.get("url"))
            link_html = (
                f' <a href="{html.escape(link, quote=True)}" style="color:{primary};text-decoration:underline;">'
                "Read more</a>"
                if link
                else ""
            )
            title_html = (
                f'<h3 style="margin:0 0 4px;font-size:16px;font-weight:700;color:#1f2933;">{title}</h3>'
                if title
                else ""
            )
            out.append(
                f"{title_html}"
                f'<p style="margin:0 0 14px;font-size:14px;line-height:1.55;color:#334e68;">{body}{link_html}</p>'
            )
    return "\n".join(out)


def render_digest_html(
    *,
    subject: str,
    subtitle: str = "",
    sections: list[dict],
    branding: dict | None = None,
    base_url: str = "",
    archive_url: str = "",
    unsubscribe_url: str = "",
    prefs_url: str = "",
) -> str:
    """Render a Mailchimp-style city weekly digest reusing the shared branded email shell."""
    t = email_layout._theme_from_branding(branding)
    primary = t["primary"]
    safe_archive = email_layout._safe_http_url(archive_url)
    safe_unsub = email_layout._safe_http_url(unsubscribe_url)
    safe_prefs = email_layout._safe_http_url(prefs_url)

    top_link_html = (
        f'<p style="margin:0 0 10px;font-size:12px;color:#52606d;">'
        f'<a href="{html.escape(safe_archive, quote=True)}" style="color:{primary};text-decoration:underline;">'
        "View this email in your browser</a></p>"
        if safe_archive
        else ""
    )

    body_parts = [
        _render_digest_section(sec, primary=primary, secondary=t["secondary"], tint=t["tint"])
        for sec in (sections or [])
        if isinstance(sec, dict)
    ]
    content_html = "\n".join(p for p in body_parts if p)

    footer_links = []
    if safe_prefs:
        footer_links.append(
            f'<a href="{html.escape(safe_prefs, quote=True)}" style="color:{primary};text-decoration:underline;">'
            "Update preferences</a>"
        )
    if safe_unsub:
        footer_links.append(
            f'<a href="{html.escape(safe_unsub, quote=True)}" style="color:{primary};text-decoration:underline;">'
            "Unsubscribe</a>"
        )
    if safe_archive:
        footer_links.append(
            f'<a href="{html.escape(safe_archive, quote=True)}" style="color:{primary};text-decoration:underline;">'
            "View archive</a>"
        )
    extra_footer = ""
    if footer_links:
        extra_footer = (
            "You are receiving this email because you subscribed to city updates.<br>"
            + " &nbsp;&middot;&nbsp; ".join(footer_links)
        )

    return email_layout._render_email_shell(
        content_html,
        subject=subject,
        subtitle=subtitle,
        branding=branding,
        base_url=base_url,
        top_link_html=top_link_html,
        extra_footer_html=extra_footer,
    )


def _digest_item_text(item: dict) -> str:
    status = str(item.get("status") or "").strip().upper()
    when = str(item.get("when") or "").strip()
    title = str(item.get("title") or "").strip()
    loc = str(item.get("location") or "").strip()
    body = str(item.get("body") or "").strip()
    head = " — ".join(p for p in (when, title) if p)
    if status:
        head = f"[{status}] {head}" if head else f"[{status}]"
    return "\n".join(p for p in (head, loc, body) if p)


def render_digest_text(
    *,
    subject: str,
    subtitle: str = "",
    sections: list[dict],
    archive_url: str = "",
    unsubscribe_url: str = "",
) -> str:
    """Plain-text fallback for a city weekly digest."""
    lines = [subject.strip()]
    if subtitle.strip():
        lines.append(subtitle.strip())
    if archive_url:
        lines.append(f"View in browser: {archive_url}")
    for sec in sections or []:
        items = [it for it in (sec.get("items") or []) if isinstance(it, dict)] if isinstance(sec, dict) else []
        if not items:
            continue
        lines.extend(["", str(sec.get("heading") or sec.get("kind") or "").upper()])
        for item in items:
            text = _digest_item_text(item)
            if text:
                lines.extend([text, ""])
    if unsubscribe_url:
        lines.append(f"Unsubscribe: {unsubscribe_url}")
    return "\n".join(lines).strip()


def parse_mailchimp_csv(raw: bytes) -> dict:
    """Parse a Mailchimp audience export CSV, keeping only valid, deduplicated subscribed emails."""
    rows = csv_utils.read_csv_upload(raw)
    if not rows:
        return {"emails": [], "invalid": 0, "skipped_status": 0}
    keys = set(rows[0].keys())
    email_col = "email address" if "email address" in keys else ("email" if "email" in keys else "")
    status_col = "status" if "status" in keys else ("email status" if "email status" in keys else "")
    if not email_col:
        raise ValueError("CSV must contain an 'Email Address' or 'Email' column.")

    emails: list[str] = []
    seen: set[str] = set()
    invalid = 0
    skipped_status = 0
    for row in rows:
        raw_email = (row.get(email_col) or "").strip()
        if not raw_email:
            continue
        if status_col:
            status_val = (row.get(status_col) or "").strip().lower()
            if status_val and status_val != "subscribed":
                skipped_status += 1
                continue
        try:
            clean = validate_optional_email(raw_email)
        except ValueError:
            invalid += 1
            continue
        if not clean:
            invalid += 1
            continue
        key = clean.lower()
        if key not in seen:
            seen.add(key)
            emails.append(clean)
    return {"emails": emails, "invalid": invalid, "skipped_status": skipped_status}
