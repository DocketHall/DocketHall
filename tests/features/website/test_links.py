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

"""Links that staff type in: only ordinary web addresses and pages of this site are accepted."""

import pytest

from tests.support.payments import ok
from tests.support.questions import agree
from tests.support.website import outgoing_mail, subscribe

BAD = ["https://example.com/\\evil", "https://example.com/%5Cevil", "https://example.com/a\x07b", "javascript:alert(1)",
       "//evil.example", "/\\evil.example", "/%5cevil.example", "/ok\r\nX-Test: 1", "http://[x", "https:///x", "https://a.example/a b"]
GOOD = "https://example.com/info"


@pytest.mark.parametrize("url", BAD)
@pytest.mark.parametrize(("path", "field", "rest"), [
    ("/api/pages/quick-links", "url", {"label": "Pay"}),
    ("/api/directory/resources", "website_url", {"name": "Food shelf"}),
    ("/api/directory/locations", "website_url", {"name": "City Hall"}),
])
def test_unsafe_links_are_refused(admin_client, path, field, rest, url):
    assert admin_client.post(path, json={**rest, field: url}).status_code == 400
    made = ok(admin_client.post(path, json={**rest, field: GOOD}), 201)
    assert admin_client.patch(f"{path}/{made['id']}", json={field: url}).status_code == 400
    kept = next(r for r in ok(admin_client.get(path)) if r["id"] == made["id"])
    assert kept[field] == GOOD


@pytest.mark.parametrize("url", BAD)
def test_unsafe_links_are_not_mailed_to_subscribers(admin_client, monkeypatch, url):
    sent = outgoing_mail(monkeypatch)
    subscribe("notices")
    body = {"topic": "notices", "subject": "Update", "body": "Hello"}
    assert admin_client.post("/api/subscriptions/bulletin", json={**body, "link_path": url}).status_code == 400
    assert not sent
    ok(agree(admin_client, "POST", "/api/subscriptions/bulletin", json={**body, "link_path": GOOD}))
    assert GOOD in sent[0]["body"]


@pytest.mark.parametrize(("method", "path", "field", "rest", "pages"), [
    ("post", "/api/notices", "attachment_url", {"title": "Hearing"}, True),
    ("put", "/api/permits/admin/settings", "fee_schedule_url", {}, True),
    ("put", "/api/permits/admin/settings", "payment_url", {}, False),
    ("put", "/api/branding", "directory_url", {}, False),
])
def test_every_screen_refuses_the_same_links_in_the_same_words(admin_client, method, path, field, rest, pages):
    send = getattr(admin_client, method)
    words = "Enter a web address that starts with https:// or http://" + (", or a page of this site that starts with /" if pages else "")
    for url in (*BAD, *([] if pages else ["/permits"])):
        res = send(path, json={**rest, field: url})
        assert (res.status_code, [(p["loc"][-1], p["msg"]) for p in res.json()["detail"]]) == (400, [(field, words)]), url
    for url in (GOOD, "", *(["/permits"] if pages else [])):
        assert agree(admin_client, method.upper(), path, json={**rest, field: url}).status_code in (200, 201), url


@pytest.mark.parametrize("path", ["/\\evil.example", "/%5Cevil.example", "//evil.example", "/ok\x07"])
def test_link_previews_only_point_at_this_site(anon_client, monkeypatch, path):
    monkeypatch.setenv("APP_BASE_URL", "https://city.example")
    page = anon_client.get("/api/public/share-card", params={"path": path}).text
    clean = path.replace("\\", "").replace("%5C", "").replace("\x07", "").strip("/")
    assert f'<link rel="canonical" href="https://city.example/{clean}">' in page
