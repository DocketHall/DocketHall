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

from tests.support.payments import ok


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
    for title, hides in (("Yesterday", day(-1)), ("Today", day(0)), ("Never", None)):
        ok(admin_client.post("/api/notices", json={"title": title, "category": "news", "expires_at": hides}), 201)
    listed = {n["title"]: n["past_hide_date"] for n in ok(admin_client.get("/api/notices"))}
    assert [listed[t] for t in ("Yesterday", "Today", "Never")] == [True, False, False]
    assert all("past_hide_date" not in n for n in ok(anon_client.get("/api/notices/public")))


def test_a_bid_past_its_closing_date_is_not_counted_as_open(admin_client, anon_client):
    for title, closes in (("Closed", day(-1)), ("Last day", day(0)), ("Open ended", None)):
        ok(admin_client.post("/api/notices", json={"title": title, "category": "bid", "deadline_at": closes}), 201)
    figures = ok(anon_client.get("/api/public/transparency"))["metrics"]
    assert next(m["value"] for m in figures if m["label"] == "Open RFPs / Bids & Jobs") == 2


def test_a_bid_is_still_counted_as_open_on_its_hide_date(admin_client, anon_client):
    def count():
        metrics = ok(anon_client.get("/api/public/transparency"))["metrics"]
        return next(m["value"] for m in metrics if m["label"] == "Open RFPs / Bids & Jobs")

    before = count()
    ok(admin_client.post("/api/notices", json={"title": "Plowing", "category": "bid", "expires_at": day(0)}), 201)
    assert count() == before + 1
