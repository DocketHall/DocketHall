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

"""What an email says about its link, and the pages those links open."""

import pytest

from tests.support.mailbox import working_mail
from tests.support.payments import sql

BAD_LINK = "/api/subscriptions/unsubscribe?token=no-such-token"


@pytest.mark.parametrize(("path", "note"), [
    ("/app", " (sign-in required)"),
    ("/app/my-account", " (sign-in required)"),
    ("/app#my-permits", " (sign-in required)"),
    ("/app?payment=success", " (sign-in required)"),
    ("/apply", ""),
    ("/pay?ref=UT-1", ""),
    ("/#complaints/log", ""),
    ("reserve/hall", ""),
])
def test_only_a_link_into_the_workspace_says_to_sign_in(api_client, monkeypatch, path, note):
    from app.messages.mail import send_direct_email

    waiting = working_mail(monkeypatch)
    send_direct_email(["pat@example.com"], "News", "Hello", link_path=path)
    [(_, _, body)] = waiting()
    assert body == f"Hello\n\nOpen it online{note}: https://city.example/{path.lstrip('/')}"


def brand(title, logo=""):
    sql("INSERT INTO site_settings (id, city_title, city_name, city_logo_key) VALUES (1, %s, '', %s) "
        "ON CONFLICT (id) DO UPDATE SET city_title = EXCLUDED.city_title, city_name = '', "
        "city_logo_key = EXCLUDED.city_logo_key", title, logo)


def page(client):
    res = client.get(BAD_LINK)
    assert res.status_code == 404
    assert "img-src 'self'" in res.headers["content-security-policy"]
    return res.text


def test_the_page_names_the_city_and_shows_its_logo(anon_client):
    brand(" Oak <Ridge> \n & Co ", "preferences/city_logo_1.png")
    html = page(anon_client)
    named = "Oak &lt;Ridge&gt; &amp; Co"
    assert "<Ridge>" not in html and "DocketHall" not in html
    assert "<img src='/api/branding/logo' alt=''" in html
    assert f">{named}</p></header>" in html
    assert f"— {named}</title>" in html
    assert f"<a href='/'>Return to {named}</a>" in html


def test_a_logo_without_a_name_says_what_it_is(anon_client):
    brand("", "preferences/city_logo_1.png")
    html = page(anon_client)
    assert "<img src='/api/branding/logo' alt='City logo'" in html and "</p></header>" not in html
    assert "Return to DocketHall" in html


def test_a_city_with_neither_gets_no_header(anon_client):
    brand("")
    html = page(anon_client)
    assert "<header>" not in html and "<img" not in html
    assert "Return to DocketHall" in html


def test_a_name_without_a_logo(anon_client):
    brand("Oakridge")
    html = page(anon_client)
    assert "<img" not in html and ">Oakridge</p></header>" in html
