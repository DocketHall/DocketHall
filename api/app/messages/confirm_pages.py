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

"""Small standalone HTML pages behind links in outgoing email.

Mail scanners and link previews open every link in a message, so a link must never change anything by
being opened. These pages show a button; the change happens when the button sends a POST.
"""
from html import escape

from fastapi.responses import HTMLResponse

from ..db import pool
from ..site_settings.queries import load_city_title_or_name, load_site_settings

# same-origin, not no-referrer: browsers send "Origin: null" from a no-referrer page, which the CSRF check refuses.
_HEADERS = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "same-origin",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": (
        "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; "
        "frame-ancestors 'none'"
    ),
}


def _city() -> tuple[str, bool]:
    """The city's name, "" when it has none, and whether it has a logo."""
    with pool.connection() as conn:
        name = " ".join(load_city_title_or_name(conn).split())
        return name, bool(load_site_settings(conn)["city_logo_key"])


def _masthead(name: str, has_logo: bool) -> str:
    logo = (
        f"<img src='/api/branding/logo' alt='{'' if name else 'City logo'}' style='max-height:72px;max-width:100%;'>"
        if has_logo
        else ""
    )
    words = f"<p style='font-size:1.25rem;font-weight:bold;margin:0.5rem 0;'>{escape(name)}</p>" if name else ""
    return f"<header>{logo}{words}</header>" if logo or words else ""


def email_link_page(
    title: str,
    message: str,
    *,
    action: str = "",
    button: str = "",
    link: str = "",
    link_text: str = "",
    status_code: int = 200,
) -> HTMLResponse:
    """Render a page with plain-text ``message`` and, when ``action`` is given, one button that POSTs to it."""
    form = (
        f"<form method='post' action='{escape(action, quote=True)}'>"
        "<button type='submit' style='font-size:1rem;padding:0.75rem 1.25rem;cursor:pointer;'>"
        f"{escape(button)}</button></form>"
        if action
        else ""
    )
    if link:
        form += (
            f"<p><a href='{escape(link, quote=True)}' style='display:inline-block;font-size:1rem;padding:0.75rem 1.25rem;"
            f"background:#1d4ed8;color:#fff;border-radius:6px;'>{escape(link_text)}</a></p>"
        )
    name, has_logo = _city()
    site = name or "DocketHall"
    return HTMLResponse(
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        "<meta name='robots' content='noindex'>"
        f"<title>{escape(title)} — {escape(site)}</title></head>"
        "<body style='font-family:sans-serif;max-width:520px;margin:3rem auto;padding:1rem;'>"
        f"{_masthead(name, has_logo)}<main><h1>{escape(title)}</h1><p>{escape(message)}</p>{form}"
        f"<p><a href='/'>Return to {escape(site)}</a></p></main></body></html>",
        status_code=status_code,
        headers=_HEADERS,
    )
