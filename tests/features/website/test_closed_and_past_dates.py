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

"""Staff see which forms have closed and which notices have stopped showing, and closed bids are not counted as open."""

from datetime import timedelta

from tests.support.payments import ok, sql
from tests.support.questions import agree


def day(offset: int) -> str:
    from app.civic_time import city_today

    return (city_today() + timedelta(days=offset)).isoformat()


def test_the_staff_list_says_which_forms_have_closed(admin_client):
    for title, closes in (("Yesterday", day(-1)), ("Today", day(0)), ("Never", None)):
        body = {"title": title, "closes_at": closes, "fields": [{"label": "Note"}]}
        ok(admin_client.post("/api/forms", json=body), 201)
    listed = {f["title"]: f["is_closed"] for f in ok(admin_client.get("/api/forms"))}
    assert [listed[t] for t in ("Yesterday", "Today", "Never")] == [True, False, False]


def test_the_staff_list_says_which_notices_are_past_their_hide_date(admin_client, anon_client):
    for title, hides in (("Yesterday", day(0)), ("Today", day(0)), ("Never", None)):
        ok(agree(admin_client, "POST", "/api/notices", json={"title": title, "category": "news", "expires_at": hides}), 201)
    sql("UPDATE city_notices SET expires_at = %s WHERE title = 'Yesterday'", day(-1))
    listed = {n["title"]: n["past_hide_date"] for n in ok(admin_client.get("/api/notices"))}
    assert [listed[t] for t in ("Yesterday", "Today", "Never")] == [True, False, False]
    assert all("past_hide_date" not in n for n in ok(anon_client.get("/api/notices/public")))


def test_a_bid_past_its_closing_date_is_not_counted_as_open(admin_client, anon_client):
    for title, closes in (("Closed", day(-1)), ("Last day", day(0)), ("Open ended", None)):
        ok(agree(admin_client, "POST", "/api/notices", json={"title": title, "category": "bid", "deadline_at": closes}), 201)
    ok(agree(admin_client, "POST", "/api/notices", json={"title": "Road closed", "category": "news"}), 201)
    figures = ok(anon_client.get("/api/public/transparency"))["metrics"]
    assert next(m["value"] for m in figures if m["label"] == "Open RFPs / Bids & Jobs") == 2


def test_a_bid_is_still_counted_as_open_on_its_hide_date(admin_client, anon_client):
    def count():
        metrics = ok(anon_client.get("/api/public/transparency"))["metrics"]
        return next(m["value"] for m in metrics if m["label"] == "Open RFPs / Bids & Jobs")

    before = count()
    ok(agree(admin_client, "POST", "/api/notices", json={"title": "Plowing", "category": "bid", "expires_at": day(0)}), 201)
    assert count() == before + 1


def refused(res, field="expires_at"):
    assert res.status_code == 400 and res.json()["detail"][0]["loc"] == ["body", field], res.text


def test_a_notice_cannot_be_hidden_before_it_is_published(admin_client):
    url, yesterday, last_month = "/api/notices", day(-1), f"{day(-30)}T12:00:00Z"
    refused(admin_client.post(url, json={"title": "Gone", "expires_at": yesterday}))
    refused(admin_client.post(url, json={"title": "Later", "is_published": False, "publish_at": "2099-06-10T18:00:00Z", "expires_at": "2099-06-09"}))
    ok(agree(admin_client, "POST", url, json={"title": "Old", "publish_at": last_month, "expires_at": yesterday}), 201)
    ok(agree(admin_client, "POST", url, json={"title": "Today", "expires_at": day(0)}), 201)
    draft = f"{url}/{ok(admin_client.post(url, json={'title': 'Draft', 'is_published': False, 'expires_at': yesterday}), 201)['id']}"
    refused(admin_client.patch(draft, json={"is_published": True}))
    assert ok(admin_client.get(draft))["is_published"] is False
    refused(admin_client.patch(draft, json={"publish_at": "2099-06-10T18:00:00Z"}))
    ok(admin_client.patch(draft, json={"title": "Still a draft", "expires_at": day(-2)}))
    ok(agree(admin_client, "PATCH", draft, json={"is_published": True, "expires_at": day(0)}))
    refused(admin_client.patch(draft, json={"expires_at": day(-400)}))


def test_a_notice_that_ended_can_still_be_corrected(admin_client):
    made = ok(agree(admin_client, "POST", "/api/notices", json={"title": "Old"}), 201)
    sql("UPDATE city_notices SET expires_at = '2020-01-01'")
    assert ok(admin_client.patch(f"/api/notices/{made['id']}", json={"title": "Older"}))["title"] == "Older"


def test_a_page_is_not_published_without_content(admin_client):
    url = "/api/pages"
    refused(admin_client.post(url, json={"title": "Parks", "body": "  "}), "body")
    page = f"{url}/{ok(admin_client.post(url, json={'title': 'Parks', 'is_public': False}), 201)['id']}"
    refused(admin_client.patch(page, json={"is_public": True}), "body")
    ok(admin_client.patch(page, json={"is_public": True, "body": "Open at dawn"}))
    refused(admin_client.patch(page, json={"body": ""}), "body")
    ok(admin_client.patch(page, json={"summary": "Hours"}))
    assert [(p["is_public"], p["body"]) for p in ok(admin_client.get(url)) if p["title"] == "Parks"] == [(True, "Open at dawn")]


def test_an_empty_page_from_before_can_still_be_renamed(admin_client):
    sql("INSERT INTO city_pages (slug, title) VALUES ('old', 'Old')")
    ok(admin_client.patch(f"/api/pages/{sql('SELECT id FROM city_pages WHERE slug = %s', 'old')[0]}", json={"title": "Older"}))
