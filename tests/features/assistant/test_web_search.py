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

"""Web search."""

from __future__ import annotations

import socket
import unittest
from types import SimpleNamespace

import pytest
from app import external_search
from app.external_search import extract_excerpt, html_to_text, normalize_external_urls, validate_public_url


class WebSearchTests(unittest.TestCase):
    def test_validate_blocks_private_and_local_targets(self):
        for bad in (
            "http://localhost/admin",
            "http://127.0.0.1:8080/",
            "http://169.254.169.254/latest/meta-data/",
            "http://10.0.0.1/",
            "http://192.168.1.1/",
            "ftp://example.com/file",
            "http://myservice.internal/",
        ):
            with self.assertRaises(ValueError, msg=f"Expected ValueError for {bad}"):
                validate_public_url(bad, resolve_dns=False)

    def test_normalize_deduplicates_and_prepends_https(self):
        urls = normalize_external_urls(
            ["example.gov", "https://example.gov", "https://cityofoakridge.com/", ""],
            resolve_dns=False,
        )
        self.assertEqual(urls, ["https://example.gov/", "https://cityofoakridge.com/"])

    def test_html_to_text_and_excerpt(self):
        raw = "<html><head><title>City Hall Hours</title><script>var x=1;</script></head><body><h1>Hours</h1><p>City Hall is open Monday through Friday 8 AM to 4 PM.</p></body></html>"
        title, text = html_to_text(raw)
        self.assertEqual(title, "City Hall Hours")
        self.assertNotIn("var x=1", text)
        excerpt = extract_excerpt(text, ["Friday"])
        self.assertIn("Monday through Friday", excerpt)


SITE = "https://example.com/"


@pytest.fixture()
def pages(monkeypatch):
    """A stand-in website. Returns its pages by path, and records what was fetched."""
    site = SimpleNamespace(pages={}, fetched=[], clock=0.0, seconds_per_page=0.0)

    def fetch(url, *, allowed_hosts):
        site.fetched.append(url)
        site.clock += site.seconds_per_page
        return site.pages.get(url.removeprefix(SITE).split("?")[0] or ("search" if "?s=" in url else ""), ("", ""))

    monkeypatch.setattr(external_search, "_fetch_text", fetch)
    monkeypatch.setattr(external_search, "time", SimpleNamespace(monotonic=lambda: site.clock))
    return site


def links(*paths):
    return "<html>" + "".join(f'<a href="/{p}">parking</a>' for p in paths) + "</html>", "text/html"


def test_only_a_few_pages_of_a_site_are_read(pages):
    names = [f"parking-{n}" for n in range(9)]
    pages.pages = {"": links(*names), "search": links(*names)} | {n: ("<html>parking rules</html>", "text/html") for n in names}
    assert len(external_search.search_external_websites("parking", [SITE])["results"]) == 4


def test_a_slow_site_is_given_up_after_the_time_limit(pages):
    pages.seconds_per_page = 5
    pages.pages = {"": links("parking-1", "parking-2"), "search": links("parking-1", "parking-2")}
    external_search.search_external_websites("parking", [SITE, "https://second.example/"])
    assert len(pages.fetched) == 4


def test_downloads_and_images_are_not_opened(pages):
    pages.pages = {
        "wp-json/wp/v2/search": (f'[{{"url": "{SITE}parking-a.pdf"}}]', "application/json"),
        "search": links("parking-b.pdf"),
        "sitemap.xml": (f"<loc>{SITE}parking-c.PDF</loc><loc>{SITE}parking-ok</loc>", "text/xml"),
        "": links("parking-d.jpg"),
    }
    external_search.search_external_websites("parking", [SITE])
    assert f"{SITE}parking-ok" in pages.fetched
    assert [u for u in pages.fetched if u.lower().endswith((".pdf", ".jpg"))] == []


def test_a_proxy_setting_cannot_redirect_the_checked_connection(monkeypatch):
    connected = []

    def connect(address, *_args):
        connected.append(address)
        raise ConnectionRefusedError

    monkeypatch.setenv("http_proxy", "http://127.0.0.1:9")
    monkeypatch.setattr(external_search.socket, "getaddrinfo", lambda *_a, **_k: [(socket.AF_INET, 1, 6, "", ("93.184.216.34", 0))])
    monkeypatch.setattr(external_search.socket, "create_connection", connect)
    with pytest.raises(OSError):
        external_search.ssrf_safe_urlopen("http://example.com/")
    assert connected == [("93.184.216.34", 80)]
