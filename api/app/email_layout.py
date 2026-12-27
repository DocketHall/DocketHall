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

"""Branded HTML wrapper for outgoing emails, matching the city website's palette and logo."""
from __future__ import annotations

import html
import re
from urllib.parse import urlparse

from . import tenancy
from .env import settings as env_settings
from .site_settings.queries import DEFAULT_THEME_COLORS

_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_URL_RE = re.compile(r"https?://[^\s<>\"']+")
_AMOUNT_RE = re.compile(r"\$\d[\d,]*(?:\.\d{2})?")
_REF_RE = re.compile(r"^Reference number:\s*(.+)$", re.IGNORECASE)
_PAY_HEADING_RE = re.compile(r"^PAY ONLINE NOW$", re.IGNORECASE)
_DOCKETHALL_URL = "https://www.dockethall.com"


def _safe_color(value: str | None, fallback: str) -> str:
    clean = (value or "").strip()
    return clean if _HEX_COLOR_RE.match(clean) else fallback


def _safe_http_url(value: str | None) -> str:
    clean = (value or "").strip()
    if not clean:
        return ""
    parsed = urlparse(clean)
    if parsed.scheme in ("http", "https") and parsed.netloc:
        return clean
    return ""


def _contrast_text(hex_color: str) -> str:
    """Readable foreground color (#ffffff or #1f2933) for a validated #rrggbb background."""
    r = int(hex_color[1:3], 16)
    g = int(hex_color[3:5], 16)
    b = int(hex_color[5:7], 16)
    luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0
    return "#1f2933" if luminance > 0.62 else "#ffffff"


def resolve_email_base_url() -> str:
    """Public base URL for hosted email images (city logo, DocketHall PNG).

    Uses the tenant URL in multi-tenant mode, APP_BASE_URL when configured, and falls back
    to http://localhost:8080 for local development previews.
    """
    if tenancy.is_multi_tenant():
        tenant_url = _safe_http_url(tenancy.resolve_tenant_base_url()).rstrip("/")
        if tenant_url:
            return tenant_url
    env_url = _safe_http_url(env_settings.app_base_url).rstrip("/")
    return env_url or "http://localhost:8080"


def _linkify_escaped(text: str, link_color: str) -> str:
    """Escape plain text and turn http(s) URLs into safe clickable links."""
    parts: list[str] = []
    pos = 0
    for match in _URL_RE.finditer(text):
        start, end = match.span()
        parts.append(html.escape(text[pos:start]))
        url = match.group(0)
        # Strip trailing punctuation that usually belongs to the surrounding sentence.
        trailing = ""
        while url and url[-1] in ".,;:!?)":
            trailing = url[-1] + trailing
            url = url[:-1]
        safe_url = _safe_http_url(url)
        if safe_url:
            esc_url = html.escape(safe_url, quote=True)
            parts.append(
                f'<a href="{esc_url}" style="color:{link_color};text-decoration:underline;'
                f'word-break:break-all;">{html.escape(url)}</a>'
            )
        else:
            parts.append(html.escape(url))
        parts.append(html.escape(trailing))
        pos = end
    parts.append(html.escape(text[pos:]))
    return "".join(parts).replace("\n", "<br>")


def _split_paragraphs(body: str, city_title: str) -> list[str]:
    normalized = (body or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not normalized:
        return []
    blocks = [b.strip() for b in re.split(r"\n{2,}", normalized) if b.strip()]
    # Drop the trailing plain city signature appended by outbox._signed() so it isn't duplicated above the footer.
    if city_title and len(blocks) > 1 and " ".join(blocks[-1].split()).lower() == " ".join(city_title.split()).lower():
        blocks = blocks[:-1]
    return blocks


def _render_cta_block(
    label: str,
    note: str,
    url: str,
    *,
    primary: str,
    primary_text: str,
    tint: str,
    secondary: str,
) -> str:
    esc_url = html.escape(url, quote=True)
    note_html = f'<p style="margin:0 0 16px;font-size:15px;line-height:1.5;color:#1f2933;">{_linkify_escaped(note, primary)}</p>' if note else ""
    return (
        f'<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" '
        f'style="margin:18px 0;background-color:{tint};border:1px solid {secondary};border-radius:8px;">'
        f'<tr><td style="padding:18px 20px;">'
        f'{note_html}'
        f'<table role="presentation" cellspacing="0" cellpadding="0" border="0">'
        f'<tr><td align="center" bgcolor="{primary}" style="border-radius:6px;background-color:{primary};">'
        f'<a href="{esc_url}" target="_blank" style="display:inline-block;padding:12px 22px;'
        f'font-family:-apple-system,BlinkMacSystemFont,Segoe UI,Roboto,Helvetica,Arial,sans-serif;'
        f'font-size:15px;font-weight:700;color:{primary_text};text-decoration:none;border-radius:6px;">'
        f'{html.escape(label)}</a>'
        f'</td></tr></table>'
        f'<p style="margin:12px 0 0;font-size:12px;line-height:1.45;color:#52606d;">'
        f'Button not working? Copy this link into your browser:<br>'
        f'<a href="{esc_url}" style="color:{primary};text-decoration:underline;word-break:break-all;">'
        f'{html.escape(url)}</a></p>'
        f'</td></tr></table>'
    )


def _extract_block_cta(
    block: str,
    lines: list[str],
    *,
    explicit_url: str,
    explicit_label: str,
    fallback_label: str,
) -> tuple[str, str, str, bool] | None:
    """Return (label, note, url, used_explicit) when a paragraph carries a CTA link."""
    if explicit_url and explicit_url in block:
        note = "\n".join(ln for ln in lines if explicit_url not in ln and not _PAY_HEADING_RE.match(ln))
        return explicit_label, note, explicit_url, True
    url_match = _URL_RE.search(block)
    if not explicit_url and _PAY_HEADING_RE.match(lines[0]) and url_match:
        safe_url = _safe_http_url(url_match.group(0))
        if safe_url:
            note = "\n".join(ln for ln in lines[1:] if url_match.group(0) not in ln)
            return fallback_label, note, safe_url, False
    return None


def _render_body_html(
    body: str,
    *,
    city_title: str,
    primary: str,
    primary_text: str,
    secondary: str,
    tint: str,
    action_label: str = "",
    action_url: str = "",
) -> str:
    blocks = _split_paragraphs(body, city_title)
    if not blocks:
        return ""
    amount_match = _AMOUNT_RE.search(body)
    pay_label = f"Pay {amount_match.group(0)} Online Now" if amount_match else "Pay Online Now"
    explicit_label = action_label.strip()
    explicit_url = _safe_http_url(action_url) if explicit_label else ""
    explicit_rendered = False

    parts: list[str] = []
    for i, block in enumerate(blocks):
        lines = [ln.strip() for ln in block.split("\n") if ln.strip()]
        if not lines:
            continue

        cta = _extract_block_cta(
            block,
            lines,
            explicit_url=explicit_url,
            explicit_label=explicit_label,
            fallback_label=pay_label,
        )
        if cta:
            label, note, url, used_explicit = cta
            parts.append(
                _render_cta_block(
                    label, note, url, primary=primary, primary_text=primary_text, tint=tint, secondary=secondary
                )
            )
            explicit_rendered = explicit_rendered or used_explicit
            continue

        # Highlight "Reference number: ..." lines in a subtle tinted box.
        ref_match = _REF_RE.match(block) if len(lines) == 1 else None
        if ref_match:
            ref_value = html.escape(ref_match.group(1).strip())
            parts.append(
                f'<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" '
                f'style="margin:18px 0 6px;background-color:{tint};border-left:4px solid {primary};border-radius:4px;">'
                f'<tr><td style="padding:12px 16px;font-size:14px;line-height:1.4;color:#1f2933;">'
                f'<span style="color:#52606d;font-weight:600;">Reference number:</span> '
                f'<strong style="font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:14px;">'
                f'{ref_value}</strong>'
                f'</td></tr></table>'
            )
            continue

        # Make the first paragraph read nicely when it starts with a short title line (e.g. "Ash Beach #6").
        if i == 0 and len(lines) >= 2:
            heading = html.escape(lines[0])
            rest = _linkify_escaped("\n".join(lines[1:]), primary)
            parts.append(
                f'<h1 style="margin:0 0 10px;font-size:21px;line-height:1.3;font-weight:700;color:{primary};">'
                f'{heading}</h1>'
                f'<p style="margin:0 0 16px;font-size:16px;line-height:1.55;color:#1f2933;">{rest}</p>'
            )
            continue

        # Handle "Or pay another way:" style subheading inside a paragraph.
        if len(lines) >= 2 and lines[0].endswith(":") and len(lines[0]) <= 60:
            sub = html.escape(lines[0])
            rest = _linkify_escaped("\n".join(lines[1:]), primary)
            parts.append(
                f'<p style="margin:18px 0 6px;font-size:14px;font-weight:700;color:#1f2933;">{sub}</p>'
                f'<p style="margin:0 0 14px;font-size:14px;line-height:1.55;color:#334e68;">{rest}</p>'
            )
            continue

        parts.append(
            f'<p style="margin:0 0 14px;font-size:15px;line-height:1.55;color:#1f2933;">'
            f'{_linkify_escaped(block, primary)}</p>'
        )

    if explicit_url and not explicit_rendered:
        parts.append(
            _render_cta_block(
                action_label.strip(),
                "",
                explicit_url,
                primary=primary,
                primary_text=primary_text,
                tint=tint,
                secondary=secondary,
            )
        )
    return "\n".join(parts)


def _theme_from_branding(branding: dict | None) -> dict[str, str]:
    b = branding or {}
    primary = _safe_color(b.get("theme_primary"), DEFAULT_THEME_COLORS["theme_primary"])
    secondary = _safe_color(b.get("theme_secondary"), DEFAULT_THEME_COLORS["theme_secondary"])
    tint = _safe_color(b.get("theme_tint"), DEFAULT_THEME_COLORS["theme_tint"])
    bg = _safe_color(b.get("theme_bg"), DEFAULT_THEME_COLORS["theme_bg"])
    surface = _safe_color(b.get("theme_surface"), DEFAULT_THEME_COLORS["theme_surface"])
    header_bg = _safe_color(b.get("theme_header_bg"), DEFAULT_THEME_COLORS["theme_header_bg"])
    return {
        "city_title": " ".join(str(b.get("city_title") or "").split()),
        "primary": primary,
        "secondary": secondary,
        "tint": tint,
        "bg": bg,
        "surface": surface,
        "header_bg": header_bg,
        "primary_text": _contrast_text(primary),
        "header_text": _contrast_text(header_bg),
    }


def _render_email_shell(
    content_html: str,
    *,
    subject: str = "",
    subtitle: str = "",
    branding: dict | None = None,
    base_url: str = "",
    top_link_html: str = "",
    extra_footer_html: str = "",
) -> str:
    """Shared branded card, city header, footer, and Powered by DocketHall oval pill."""
    b = branding or {}
    t = _theme_from_branding(b)
    city_title = t["city_title"]
    primary, secondary, bg, surface, header_bg = t["primary"], t["secondary"], t["bg"], t["surface"], t["header_bg"]
    header_text = t["header_text"]

    clean_base = _safe_http_url(base_url).rstrip("/")
    logo_url = f"{clean_base}/api/branding/logo" if (clean_base and b.get("has_city_logo")) else ""
    dh_logo_url = f"{clean_base}/dockethall-logo.png" if clean_base else ""

    office_address = str(b.get("office_address") or "").strip()
    office_phone = str(b.get("office_phone") or "").strip()
    footer_text = str(b.get("footer_text") or "").strip()
    city_website_url = _safe_http_url(b.get("city_website_url"))
    city_website_label = str(b.get("city_website_label") or "").strip() or "Visit City Website"

    esc_city = html.escape(city_title) if city_title else "City Portal"
    esc_subject = html.escape(" ".join((subject or "").split()))

    logo_cell = (
        f'<td style="padding-right:16px;vertical-align:middle;" width="66">'
        f'<img src="{html.escape(logo_url, quote=True)}" alt="{esc_city}" '
        f'height="58" style="display:block;height:58px;width:auto;max-width:180px;border:0;border-radius:4px;">'
        f"</td>"
        if logo_url
        else ""
    )
    subtitle_html = (
        f'<div style="font-size:13px;color:{secondary};font-weight:600;margin-top:2px;">'
        f"{html.escape(subtitle)}</div>"
        if subtitle.strip()
        else ""
    )
    header_html = (
        '<table role="presentation" cellspacing="0" cellpadding="0" border="0">'
        f"<tr>{logo_cell}"
        f'<td style="vertical-align:middle;">'
        f'<div style="font-size:19px;font-weight:700;line-height:1.25;color:{header_text};">{esc_city}</div>'
        f"{subtitle_html}</td></tr></table>"
    )

    footer_lines: list[str] = []
    if city_title:
        footer_lines.append(f'<strong style="color:#1f2933;">{esc_city}</strong>')
    if office_address:
        footer_lines.append(html.escape(office_address).replace("\n", " &middot; "))
    if office_phone:
        tel_digits = re.sub(r"[^+\d]", "", office_phone)
        if tel_digits:
            footer_lines.append(
                f'<a href="tel:{html.escape(tel_digits, quote=True)}" style="color:{primary};text-decoration:none;">'
                f"{html.escape(office_phone)}</a>"
            )
        else:
            footer_lines.append(html.escape(office_phone))
    if footer_text:
        footer_lines.append(html.escape(footer_text).replace("\n", "<br>"))
    if city_website_url:
        footer_lines.append(
            f'<a href="{html.escape(city_website_url, quote=True)}" style="color:{primary};text-decoration:underline;">'
            f"{html.escape(city_website_label)}</a>"
        )
    if extra_footer_html:
        footer_lines.append(extra_footer_html)

    footer_inner = "<br>".join(footer_lines)
    footer_block = (
        f'<tr><td style="padding:18px 28px 22px;border-top:1px solid #d9e2ec;background-color:#fafcfb;'
        f'font-size:13px;line-height:1.55;color:#52606d;border-radius:0 0 10px 10px;">'
        f"{footer_inner}</td></tr>"
        if footer_inner
        else ""
    )

    dh_icon = (
        f'<img src="{html.escape(dh_logo_url, quote=True)}" alt="" width="18" height="18" '
        f'style="display:inline-block;width:18px;height:18px;border:0;vertical-align:middle;margin-right:7px;">'
        if dh_logo_url
        else ""
    )
    powered_by_html = (
        '<table role="presentation" cellspacing="0" cellpadding="0" border="0" align="center" style="margin:18px auto 0;">'
        '<tr><td align="center" bgcolor="#ffffff" '
        'style="background-color:#ffffff;border:1px solid #cbd2d9;border-radius:999px;padding:7px 16px;">'
        f'<a href="{_DOCKETHALL_URL}" target="_blank" '
        'style="font-family:-apple-system,BlinkMacSystemFont,Segoe UI,Roboto,Helvetica,Arial,sans-serif;'
        'font-size:12px;line-height:18px;color:#334e68;text-decoration:none;display:inline-block;vertical-align:middle;">'
        f'{dh_icon}<span style="vertical-align:middle;">Powered by <strong style="color:#1f2933;">DocketHall</strong></span>'
        "</a></td></tr></table>"
    )

    return (
        "<!doctype html>"
        '<html lang="en"><head>'
        '<meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{esc_subject or esc_city}</title>"
        "</head>"
        f'<body style="margin:0;padding:0;background-color:{bg};'
        'font-family:-apple-system,BlinkMacSystemFont,Segoe UI,Roboto,Helvetica,Arial,sans-serif;'
        '-webkit-font-smoothing:antialiased;color:#1f2933;">'
        f'<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" '
        f'style="background-color:{bg};width:100%;">'
        '<tr><td align="center" style="padding:20px 16px 36px;">'
        f"{top_link_html}"
        '<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" '
        f'style="max-width:600px;width:100%;background-color:{surface};border:1px solid #d9e2ec;'
        'border-radius:10px;border-collapse:separate;overflow:hidden;">'
        f'<tr><td style="padding:20px 28px;background-color:{header_bg};'
        f'border-top:5px solid {primary};border-bottom:1px solid #d9e2ec;border-radius:9px 9px 0 0;">'
        f"{header_html}</td></tr>"
        f'<tr><td style="padding:24px 28px 22px;">{content_html}</td></tr>'
        f"{footer_block}"
        "</table>"
        f"{powered_by_html}"
        "</td></tr></table>"
        "</body></html>"
    )


def render_email_html(
    body: str,
    *,
    subject: str = "",
    branding: dict | None = None,
    base_url: str = "",
    action_label: str = "",
    action_url: str = "",
) -> str:
    """Wrap a plain-text email body in a branded, email-client-safe HTML layout."""
    t = _theme_from_branding(branding)
    content_html = _render_body_html(
        body,
        city_title=t["city_title"],
        primary=t["primary"],
        primary_text=t["primary_text"],
        secondary=t["secondary"],
        tint=t["tint"],
        action_label=action_label,
        action_url=action_url,
    )
    return _render_email_shell(content_html, subject=subject, branding=branding, base_url=base_url)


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
            body = _linkify_escaped(str(item.get("body") or ""), primary)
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
            body = _linkify_escaped(str(item.get("body") or ""), primary)
            out.append(
                '<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" '
                'style="margin-bottom:10px;background-color:#fafcfb;border:1px solid #d9e2ec;border-radius:6px;">'
                f'<tr><td style="padding:14px 16px;font-size:14px;line-height:1.55;color:#334e68;">{body}</td></tr></table>'
            )
    else:
        for item in items:
            title = html.escape(str(item.get("title") or ""))
            body = _linkify_escaped(str(item.get("body") or ""), primary)
            link = _safe_http_url(item.get("url"))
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
    t = _theme_from_branding(branding)
    primary = t["primary"]
    safe_archive = _safe_http_url(archive_url)
    safe_unsub = _safe_http_url(unsubscribe_url)
    safe_prefs = _safe_http_url(prefs_url)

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

    return _render_email_shell(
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
