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
"""Broken links on the website, and pages that nobody has looked at for a year."""
import socket
import urllib.error

import pytest

from tests.support.integrations import audits, staff
from tests.support.payments import ok, sql
from tests.support.questions import agree

GONE = "https://gone.example.com/rules"
GOOD = "https://good.example.com/"


@pytest.fixture
def answers(monkeypatch):
    """What each outside address answers: an error, or nothing for a page that works. `asked` lists who was asked."""
    from app.other_sites import http_client

    class Sites(dict):
        """The answers by address."""

    sites = Sites()
    sites.asked = []

    class Page:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return None

    def open_page(_service, request, **_options):
        sites.asked.append(request.full_url)
        if error := sites.get(request.full_url):
            raise error
        return Page()

    monkeypatch.setattr(http_client, "public_urlopen", open_page)
    return sites


def http_error(code):
    return urllib.error.HTTPError("https://x.example.com", code, "no", None, None)


def no_such_site(errno):
    error = ValueError("Could not resolve")
    error.__cause__ = socket.gaierror(errno, "no")
    return error


def make_page(admin, body, title="Rules", **fields):
    return ok(agree(admin, "POST", "/api/pages", json={"title": title, "body": body, **fields}), 201)


def nightly():
    from app.modules.communications.website_check import check_some_links
    check_some_links()


def broken(client):
    return {b["url"]: b for b in ok(client.get("/api/website-check"))["broken"]}


@pytest.mark.parametrize(("text", "found"), [
    ("See [the rules](https://a.example.com/x) and [forms](/forms/3).", {"https://a.example.com/x", "/forms/3"}),
    ("Go to https://a.example.com/x. Or (https://b.example.com/y)!", {"https://a.example.com/x", "https://b.example.com/y"}),
    ("[Write](mailto:clerk@example.com), [top](#top), [odd](//other.example.com)", set()),
])
def test_the_addresses_in_a_text(text, found):
    from app.modules.communications.website_check.content import addresses_in
    assert addresses_in(text) == found


def test_an_outside_link_is_listed_when_it_failed_on_two_days_until_it_works(admin_client, answers):
    page = make_page(admin_client, f"[Gone]({GONE}) and [good]({GOOD})")
    answers[GONE] = http_error(404)
    assert ok(admin_client.get("/api/website-check"))["not_checked_yet"] == 2
    nightly()
    assert broken(admin_client) == {}
    assert ok(admin_client.get("/api/website-check"))["not_checked_yet"] == 0

    nightly()
    assert sorted(answers.asked) == sorted([GONE, GOOD, GONE])  # what works is asked again after a week
    found = broken(admin_client)
    assert list(found) == [GONE]
    assert "404" in found[GONE]["problem"] and found[GONE]["since"] and found[GONE]["is_outside"]
    assert found[GONE]["places"] == [{"kind": "City page", "title": "Rules", "path": f"/app/pages-manage/pages?edit=page-{page['id']}"}]

    assert "404" in ok(admin_client.post("/api/website-check/links", json={"url": GONE}))["problem"]
    assert GONE in broken(admin_client)
    del answers[GONE]
    assert ok(admin_client.post("/api/website-check/links", json={"url": GONE})) == {"problem": ""}
    assert broken(admin_client) == {}

    answers.asked.clear()
    sql("UPDATE city_link_checks SET checked_at = now() - interval '7 days' WHERE url = %s", GOOD)
    nightly()
    assert answers.asked == [GOOD]


@pytest.mark.parametrize(("error", "is_broken"), [
    (http_error(410), True), (no_such_site(socket.EAI_NONAME), True), (no_such_site(socket.EAI_AGAIN), False), (ValueError("Blocked host"), False),
    (http_error(403), False), (http_error(503), False), (TimeoutError(), False), (urllib.error.URLError("refused"), False),
])
def test_only_an_answer_that_says_so_makes_a_link_broken(answers, error, is_broken):
    from app.modules.communications.website_check.checking import problem_with
    answers[GONE] = error
    assert bool(problem_with(GONE)) is is_broken


def test_a_link_to_a_page_of_this_site_is_looked_up(admin_client, answers):
    there = make_page(admin_client, "Text", title="Parks")
    make_page(admin_client, f"[Parks](/pages/{there['slug']}) [Old](/pages/gone) [Notice](/notices/999999) [Permits](/permits)")
    found = broken(admin_client)
    assert set(found) == {"/pages/gone", "/notices/999999"}
    assert not found["/pages/gone"]["is_outside"]
    ok(admin_client.patch(f"/api/pages/{there['id']}", json={"is_public": False}))
    assert f"/pages/{there['slug']}" in broken(admin_client)
    nightly()
    assert answers.asked == []


def test_only_what_is_public_is_checked_and_what_left_is_forgotten(admin_client, answers):
    ok(admin_client.post("/api/pages/quick-links", json={"label": "Rules", "url": GONE}), 201)
    make_page(admin_client, f"[Draft]({GOOD})", is_public=False)
    nightly()
    assert answers.asked == [GONE]
    assert admin_client.post("/api/website-check/links", json={"url": GOOD}).status_code == 404
    assert answers.asked == [GONE]
    sql("DELETE FROM city_quick_links")
    nightly()
    assert sql("SELECT count(*) FROM city_link_checks")[0] == 0


def test_an_old_page_is_listed_until_somebody_says_it_is_still_right(admin_client, anon_client):
    old, new = make_page(admin_client, "Text", title="Snow"), make_page(admin_client, "Text", title="Trash")
    sql("UPDATE city_pages SET updated_at = now() - interval '366 days' WHERE id = %s", old["id"])
    sql("UPDATE city_pages SET updated_at = now() - interval '364 days' WHERE id = %s", new["id"])

    def listed():
        return [item["title"] for item in ok(admin_client.get("/api/website-check"))["old"] if item["title"] in ("Snow", "Trash")]

    assert listed() == ["Snow"]
    clerk = staff("pages.manage")
    assert ok(clerk.post("/api/website-check/reviews", json={"content": f"page-{old['id']}"})) == {"content": f"page-{old['id']}"}
    assert listed() == []
    assert [entry[1:] for entry in audits("website.reviewed")] == [("website.reviewed", "city_content_reviews", f"page-{old['id']}")]
    sql("UPDATE city_content_reviews SET reviewed_at = now() - interval '366 days'")
    assert listed() == ["Snow"]

    assert clerk.post("/api/website-check/reviews", json={"content": "page-999999"}).status_code == 404
    assert staff("blog.manage").get("/api/website-check").status_code == 403
    assert anon_client.get("/api/website-check").status_code == 401
