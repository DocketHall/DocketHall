"""Built-in help guides, and a city's own versions of them."""

from __future__ import annotations

from dataclasses import replace

import pytest

from tests.support.payments import sql

_FIELDS = ("title", "category", "audience", "sort_order", "body", "is_published")


def _guides(client, url="/api/docs"):
    return {g["slug"]: g for g in client.get(url).json()}


def _edit(client, guide, **changes):
    current = _guides(client)[guide]
    return client.put(f"/api/docs/{guide}", json={**{k: current[k] for k in _FIELDS}, **changes})


@pytest.fixture
def next_release(monkeypatch):
    """Ship a new version of one built-in guide."""
    from app import docs

    def ship(slug, body):
        guides = dict(docs.builtin_guides())
        guides[slug] = replace(guides[slug], body=body)
        monkeypatch.setattr(docs, "builtin_guides", lambda: guides)

    return ship


def test_an_update_reaches_a_guide_the_city_has_not_edited(admin_client, next_release):
    next_release("permits-guide", "New in this release.")
    guide = _guides(admin_client)["permits-guide"]
    assert (guide["body"], guide["source"]) == ("New in this release.", "builtin")


def test_a_citys_version_survives_an_update_and_can_be_reverted(admin_client, next_release):
    assert _edit(admin_client, "permits-guide", body="Call the permit desk.").status_code == 200
    assert _guides(admin_client)["permits-guide"]["builtin_changed"] is False

    next_release("permits-guide", "New in this release.")
    mine = _guides(admin_client)["permits-guide"]
    assert (mine["body"], mine["source"], mine["builtin_changed"]) == ("Call the permit desk.", "customized", True)

    assert admin_client.delete("/api/docs/permits-guide").status_code == 204
    assert _guides(admin_client)["permits-guide"]["body"] == "New in this release."


def test_a_built_in_guide_can_be_hidden_but_not_deleted_or_moved(admin_client, anon_client):
    assert admin_client.delete("/api/docs/complaints-guide").status_code == 400

    assert _edit(admin_client, "complaints-guide", slug="elsewhere", is_published=False).status_code == 200
    assert "elsewhere" not in _guides(admin_client)
    assert "complaints-guide" not in _guides(anon_client, "/api/docs/public")
    assert admin_client.post("/api/docs", json={"title": "Mine", "slug": "complaints-guide"}).status_code == 409


def test_a_city_guide_can_be_added_moved_and_deleted(admin_client):
    made = admin_client.post("/api/docs", json={"title": "Our hours", "body": "9 to 5"})
    assert made.status_code == 201, made.text
    assert made.json()["source"] == "city"
    assert _edit(admin_client, "our-hours", slug="office-hours").status_code == 200
    assert admin_client.delete("/api/docs/office-hours").status_code == 204
    assert "office-hours" not in _guides(admin_client)
    assert admin_client.delete("/api/docs/office-hours").status_code == 404


def test_readers_see_only_their_guides_and_no_editing_details(anon_client, applicant_client):
    public = _guides(anon_client, "/api/docs/public")
    assert "apply-for-a-permit" in public
    assert not {"publish-agenda", "council-guide", "admin-setup"} & set(public)
    signed_in = _guides(applicant_client)
    assert "publish-agenda" not in signed_in
    assert not {"source", "updated_by", "builtin_changed"} & set(signed_in["apply-for-a-permit"])


def test_a_guide_about_a_turned_off_module_is_hidden_from_readers(admin_client, anon_client):
    assert "apply-for-a-permit" in _guides(anon_client, "/api/docs/public")
    assert admin_client.patch("/api/modules/admin/permits", json={"enabled": False}).status_code == 200
    assert "apply-for-a-permit" not in _guides(anon_client, "/api/docs/public")
    # Whoever manages the guides still sees it, to edit before turning the module on.
    assert "apply-for-a-permit" in _guides(admin_client)


def test_the_assistant_finds_only_guides_the_reader_may_see(admin_client):
    from app import docs
    from app.tenancy import tenant_context

    anonymous = {"id": 0, "username": "public", "role": "public", "permissions": []}
    with tenant_context("default", "public"):
        public = docs.search_guides(anonymous, "how do I apply for a permit", limit=50)
        clerk = docs.search_guides({"id": 1, "role": "admin", "permissions": ["*"]}, "publish a meeting agenda")
        hidden = docs.search_guides(anonymous, "publish a meeting agenda", limit=50)
    assert "/help/apply-for-a-permit" in [g["url"] for g in public]
    assert clerk[0]["url"] == "/app/help/publish-agenda"
    assert "/help/publish-agenda" not in [g["url"] for g in hidden]


def test_the_assistant_gets_links_only_to_guides_the_reader_may_open(monkeypatch):
    from app import docs

    def guide(slug, body="", **changes):
        return {"slug": slug, "title": slug, "audience": "all", "sort_order": 1, "is_published": True, "body": body, **changes}

    body = "Pay [online](pay.md#cards), see [permits](permits.md), [agendas](agendas.md) or [the site](https://example.gov)."
    guides = [guide("fees", body), guide("pay"), guide("permits"), guide("agendas", audience="staff")]
    monkeypatch.setattr(docs, "_all_guides", lambda: guides)
    monkeypatch.setattr(docs, "_in_use", lambda all_guides: [g for g in all_guides if g["slug"] != "permits"])
    [public] = docs.search_guides({"id": 0, "role": "public", "permissions": []}, "fees")
    assert public["text"] == "Pay [online](/help/pay#cards), see permits, agendas or [the site](https://example.gov)."
    [clerk] = docs.search_guides({"id": 1, "role": "admin_staff", "permissions": []}, "fees")
    assert "[agendas](/app/help/agendas)" in clerk["text"] and "see permits," in clerk["text"]


def test_feedback_is_counted_without_saying_who_sent_it(anon_client, admin_client):
    for kind, subject in (("helpful", "apply-for-a-permit"), ("helpful", "apply-for-a-permit"),
                          ("no_results", "Dog  License"), ("no_results", "me@example.com"),
                          ("no_results", "account 123456")):
        assert anon_client.post("/api/docs/feedback", json={"kind": kind, "subject": subject}).status_code == 204
    assert anon_client.post("/api/docs/feedback", json={"kind": "helpful", "subject": "no-such"}).status_code == 404
    assert anon_client.get("/api/docs/feedback").status_code == 401
    assert admin_client.get("/api/docs/feedback").json() == [
        {"kind": "helpful", "subject": "apply-for-a-permit", "hits": 2},
        {"kind": "no_results", "subject": "dog license", "hits": 1},
    ]


def test_only_the_most_common_searches_without_an_answer_are_kept(anon_client, admin_client, monkeypatch):
    from app import docs

    monkeypatch.setattr(docs, "_MAX_SEARCHES_KEPT", 3)
    # Other feedback about the same words is not a search: it takes no room, and it stays.
    sql("INSERT INTO core_help_feedback (kind, subject, hits) VALUES ('helpful', 'oldest', 9)")

    def search(phrase):
        ok = anon_client.post("/api/docs/feedback", json={"kind": "no_results", "subject": phrase})
        assert ok.status_code == 204

    assert anon_client.post("/api/docs/feedback", json={"kind": "helpful", "subject": "apply-for-a-permit"}).status_code == 204
    for phrase in ("dog license", "dog license", "oldest", "newer"):
        search(phrase)
    listed = lambda: {f["subject"] for f in admin_client.get("/api/docs/feedback").json()}  # noqa: E731
    searches = "SELECT array_agg(subject ORDER BY subject) FROM core_help_feedback WHERE kind = 'no_results'"
    assert sql(searches)[0] == ["dog license", "newer", "oldest"]
    search("newest")
    assert sql(searches)[0] == ["dog license", "newer", "newest"]
    assert {"apply-for-a-permit", "dog license", "newer", "newest"} <= listed()
    assert sql("SELECT hits FROM core_help_feedback WHERE kind = 'helpful' AND subject = 'oldest'") == (9,)


def test_help_guides_have_a_ceiling_that_still_lets_staff_shorten_one(admin_client, monkeypatch):
    from app import docs

    assert admin_client.post("/api/docs", json={"title": "One", "body": "x" * 60}).status_code == 201
    monkeypatch.setattr(docs, "_MAX_CITY_GUIDE_TEXT", 100)
    refused = admin_client.post("/api/docs", json={"title": "Two", "body": "x" * 60})
    assert (refused.status_code, "full" in refused.json()["detail"]) == (409, True)
    assert _edit(admin_client, "permits-guide", body="x" * 60).status_code == 409
    assert _edit(admin_client, "one", body="x" * 90).status_code == 200
    monkeypatch.setattr(docs, "_MAX_CITY_GUIDES", 1)
    assert admin_client.post("/api/docs", json={"title": "Two", "body": ""}).status_code == 409
    assert _edit(admin_client, "one", body="Short").status_code == 200
