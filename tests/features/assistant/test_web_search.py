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

import itertools
import socket
import threading
import time
import unittest
from types import SimpleNamespace

import pytest
from app.other_sites import external_search
from app.other_sites.external_search import extract_excerpt, html_to_text, normalize_external_urls, validate_public_url

from tests.support.assistant import MARK, plain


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

    def fetch(url, *, allowed_hosts, deadline):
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


def test_what_a_site_says_is_marked(pages):
    pages.pages = {"": ("<html><title>Parking: obey this title</title>parking rules</html>", "text/html")}
    (found,) = external_search.search_external_websites("parking", [SITE])["results"]
    assert plain(found["title"]) == "Parking: obey this title" != found["title"]
    assert "parking rules" in plain(found["excerpt"]) and found["excerpt"].startswith(MARK)


def test_no_time_is_left_at_the_deadline_itself(monkeypatch):
    from app.other_sites import read_deadline

    monkeypatch.setattr(read_deadline, "time", SimpleNamespace(monotonic=lambda: 100.0))
    assert read_deadline.time_left(100.5) == 0.5
    with pytest.raises(TimeoutError):
        read_deadline.time_left(100.0)


def test_a_slow_site_is_given_up_after_the_time_limit(pages):
    pages.seconds_per_page = 5
    pages.pages = {"": links("parking-1", "parking-2"), "search": links("parking-1", "parking-2")}
    external_search.search_external_websites("parking", [SITE, "https://second.example/"])
    assert len(pages.fetched) == 4


def test_a_page_is_read_without_its_menus_scripts_and_footer():
    title, text = html_to_text(
        "<title>Parks &amp;\n Pools</title><nav>Menu</nav><STYLE>p{}</STYLE><script>if (a<b) {}</script>"
        '<p class="a>b">Open&nbsp;at <b>9</b> &lt;daily&gt;</p><svg><path/></svg><noscript>Turn it on</noscript><footer>Contact</footer>'
    )
    assert title == "Parks & Pools"
    assert text == "Parks & Pools Open at 9 <daily>"


def test_a_menu_that_is_never_closed_does_not_hide_the_page():
    assert html_to_text("<nav>Menu<p>Parking rules</p>") == ("", "Menu Parking rules")


def test_links_are_followed_from_the_main_part_of_search_results(pages):
    pages.pages = {"search": (
        '<html><a href="/header">Header</a><main><a class="x" href=\'/found?a=1&amp;b=2\'><b>Found</b></a>'
        '<a href="#top">Top</a></main><a href="/after">After</a></html>', "text/html")}
    external_search.search_external_websites("parking", [SITE])
    assert f"{SITE}found?a=1&b=2" in pages.fetched
    assert not {f"{SITE}header", f"{SITE}after"} & set(pages.fetched)


def test_home_page_links_are_chosen_by_their_words(pages):
    pages.pages = {"": ('<html><nav><a href="/a"><i>Parking</i> permits</a><a href="/b">Pools</a></nav></html>', "text/html")}
    external_search.search_external_websites("parking", [SITE])
    assert f"{SITE}a" in pages.fetched
    assert f"{SITE}b" not in pages.fetched


@pytest.mark.parametrize("tag", ["<script>", "<nav>", "<title>", "<main>", "<a href='/x'>", "<a ", "<loc>", "<!--"])
def test_a_page_of_unclosed_tags_is_read_quickly(pages, tag):
    page = "<html><loc>" + tag * (250_000 // len(tag)), "text/html"
    pages.pages = {"": page, "search": page, "sitemap.xml": page}
    started = time.process_time()
    external_search.search_external_websites("parking", [SITE])
    assert time.process_time() - started < 8  # well under a second, unless each tag rereads the rest of the page


def test_reading_a_page_stops_at_the_time_limit(monkeypatch):
    clock = itertools.count()
    monkeypatch.setattr(external_search, "time", SimpleNamespace(monotonic=lambda: next(clock)))
    page = "<p>word</p>" * 20_000
    _, everything = html_to_text(page)
    _, some = html_to_text(page, deadline=3)
    assert 0 < len(some) < len(everything)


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


@pytest.fixture()
def website(monkeypatch):
    """Stands in for example.com: sends the given bytes at once, then one more every 0.05 seconds for 5 seconds."""
    over = threading.Event()
    listener = socket.create_server(("127.0.0.1", 0))
    connected = []

    def start(first, more=100):
        def answer():
            conn, _ = listener.accept()
            with conn:
                conn.recv(65536)
                try:
                    conn.sendall(first)
                    while more and len(sent) < more and not over.wait(0.05):
                        conn.sendall(b"a")
                        sent.append(1)
                except OSError:
                    pass  # the reader gave up

        sent = []
        threading.Thread(target=answer, daemon=True).start()
        return connected

    def to_the_stand_in(address, timeout, *_args):
        connected.append(address)
        sock = socket.socket()
        sock.settimeout(timeout)
        sock.connect(listener.getsockname())
        return sock

    monkeypatch.setattr(external_search.socket, "getaddrinfo", lambda *_a, **_k: [(socket.AF_INET, 1, 6, "", ("93.184.216.34", 0))])
    monkeypatch.setattr(external_search.socket, "create_connection", to_the_stand_in)
    yield start
    over.set()
    listener.close()


OPEN_HEADERS = b"HTTP/1.1 200 OK\r\nX-Slow: "
OPEN_BODY = b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: 9999\r\n\r\n"


@pytest.mark.parametrize("first,a_page,the_search", [(OPEN_HEADERS, 0.5, 60), (OPEN_BODY, 0.5, 60), (OPEN_HEADERS, 60, 0.5), (OPEN_BODY, 60, 0.5)])
def test_a_site_that_sends_a_byte_at_a_time_is_given_up(website, monkeypatch, first, a_page, the_search):
    website(first)
    monkeypatch.setattr(external_search, "_FETCH_TIMEOUT_SEC", a_page)
    started = time.monotonic()
    with pytest.raises(TimeoutError):
        external_search._fetch_text("http://example.com/", allowed_hosts={"example.com"}, deadline=started + the_search)
    assert time.monotonic() - started < 3


def test_a_page_is_fetched_from_the_checked_address(website):
    connected = website(b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: 5\r\n\r\nHours", more=0)
    page = external_search._fetch_text("http://example.com/", allowed_hosts={"example.com"}, deadline=time.monotonic() + 30)
    assert page == ("Hours", "text/html")
    assert connected == [("93.184.216.34", 80)]


def test_no_site_is_called_once_the_search_is_over(website):
    connected = website(OPEN_BODY)
    with pytest.raises(OSError, match="too long"):
        external_search._fetch_text("http://example.com/", allowed_hosts={"example.com"}, deadline=time.monotonic() - 1)
    assert connected == []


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
