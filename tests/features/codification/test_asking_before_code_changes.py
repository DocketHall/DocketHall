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


import pytest

from tests.support.payments import ok, sql
from tests.support.questions import agree

URL = "/api/codification"


@pytest.fixture
def chapter(admin_client):
    return ok(admin_client.post(f"{URL}/chapters", json={"code_prefix": "9XX", "title": "Animals"}), 201)["id"]


def _section(admin, chapter, number="901", **fields):
    return ok(agree(admin, "POST", f"{URL}/sections", json={"chapter_id": chapter, "section_number": number, "title": "Dogs", **fields}), 201)["id"]


@pytest.fixture
def subscriber(monkeypatch):
    """One person signed up for the City Code, and outgoing email that works."""
    from app import subscriptions

    monkeypatch.setattr(subscriptions, "get_smtp_config", lambda conn: {"host": "mail.example"})
    monkeypatch.setattr("app.modules.codification.services.notify_topic_subscribers", lambda *a, **k: None)
    sql("INSERT INTO public_subscriptions (email, topic, token, is_active) VALUES ('pat@home.example', 'codification', 'tok-ask', TRUE) RETURNING 1")


@pytest.mark.parametrize(("overwrite", "publish", "title"), [
    (True, False, "Replace sections that are already here?"),
    (False, True, "Publish the sections you import?"),
    (True, True, "Replace sections and publish the import?"),
    (False, False, None),
])
def test_an_import_asks_when_it_replaces_or_publishes(admin_client, chapter, overwrite, publish, title):
    body = {"target_chapter_id": chapter, "chapters": [{"sections": [{"section_number": "901", "title": "Dogs", "body": "On a lead."}]}],
            "overwrite_existing": overwrite, "publish_immediately": publish}
    res = admin_client.post(f"{URL}/import-tree", json=body)
    assert (res.json()["question"]["title"] if res.status_code == 409 else None) == title
    count = sql("SELECT count(*) FROM code_sections WHERE chapter_id = %s", chapter)[0]
    assert count == (0 if title else 1)
    ok(agree(admin_client, "POST", f"{URL}/import-tree", json=body))


def test_every_part_of_an_import_asks_the_same(admin_client, chapter):
    seen = set()
    for number in ("901", "902"):
        body = {"target_chapter_id": chapter, "chapters": [{"sections": [{"section_number": number, "title": "Dogs"}]}], "overwrite_existing": True}
        seen.add(admin_client.post(f"{URL}/import-tree", json=body).json()["question"]["seen"])
    assert len(seen) == 1


@pytest.mark.parametrize("action", ["publish", "unpublish", "split", "reformat", "move_chapter", "delete"])
def test_a_bulk_change_names_the_section_and_changes_nothing_unasked(admin_client, chapter, action):
    section = _section(admin_client, chapter, body="Text.")
    asked = admin_client.post(f"{URL}/sections/bulk-action", json={"section_ids": [section], "action": action, "target_chapter_id": chapter})
    assert asked.status_code == 409 and "901 (Dogs)" in asked.json()["question"]["title"]
    assert ("cannot be undone" in asked.json()["detail"]) == (action == "delete")
    assert sql("SELECT is_published FROM code_sections WHERE id = %s", section)[0] is False


@pytest.mark.parametrize(("options", "asks"), [
    ({"only_empty": True, "reformat_existing": False, "split_existing_monoliths": False}, False),
    ({"only_empty": False, "reformat_existing": False, "split_existing_monoliths": False}, True),
    ({"only_empty": True, "reformat_existing": True, "split_existing_monoliths": False}, True),
    ({"only_empty": True, "reformat_existing": False, "split_children": True, "split_existing_monoliths": True}, True),
    ({"only_empty": True, "reformat_existing": False, "split_children": False, "split_existing_monoliths": True}, False),
])
def test_reading_linked_pdfs_asks_only_when_text_is_replaced(admin_client, chapter, options, asks):
    ok(admin_client.post(f"{URL}/import-linked-pdfs", json={"chapter_id": chapter, **options}))  # it has no sections yet
    _section(admin_client, chapter)
    res = admin_client.post(f"{URL}/import-linked-pdfs", json={"chapter_id": chapter, **options})
    assert res.status_code == (409 if asks else 200), res.text


def test_publishing_a_section_says_who_is_emailed(admin_client, chapter, subscriber):
    section = _section(admin_client, chapter, body="Text.")
    asked = admin_client.patch(f"{URL}/sections/{section}", json={"is_published": True})
    assert asked.status_code == 409 and "901 (Dogs)" in asked.json()["question"]["title"] and "1 person" in asked.json()["detail"]
    ok(agree(admin_client, "PATCH", f"{URL}/sections/{section}", json={"is_published": True}))
    edit = {"body": "New text."}
    assert "1 person" in admin_client.patch(f"{URL}/sections/{section}", json=edit).json()["detail"]
    ok(admin_client.patch(f"{URL}/sections/{section}", json={**edit, "notify_subscribers": False}))


def test_an_edit_that_emails_nobody_does_not_ask(admin_client, chapter):
    section = _section(admin_client, chapter, body="Text.", is_published=True)
    ok(admin_client.patch(f"{URL}/sections/{section}", json={"body": "New text."}))


def test_splitting_says_into_how_many(admin_client, chapter):
    section = _section(admin_client, chapter)
    body = {"body": "901.010. LEADS. Dogs are on a lead.\n\n901.020. TAGS. Dogs wear a tag."}
    asked = admin_client.post(f"{URL}/sections/{section}/split?apply=true", json=body)
    assert asked.status_code == 409 and asked.json()["question"]["title"] == "Split section 901 into 2 sub-sections?"


def test_a_hidden_chapter_asks_before_it_is_public_and_not_before_it_is_hidden(admin_client, chapter):
    _section(admin_client, chapter, body="Text.", is_published=True)
    public = ok(admin_client.post(f"{URL}/chapters", json={"code_prefix": "9YY", "title": "Birds"}), 201)["id"]
    _section(admin_client, public, "902", body="Text.", is_published=True)  # not counted
    url = f"{URL}/chapters/{chapter}"
    ok(admin_client.patch(url, json={"is_published": True}))  # it is public already
    ok(admin_client.patch(url, json={"is_published": False}))
    ok(admin_client.patch(url, json={"title": "Pets"}))
    asked = admin_client.patch(url, json={"is_published": True})
    assert asked.status_code == 409 and asked.json()["question"]["title"] == "Publish chapter 9XX (Pets)?"
    assert asked.json()["question"]["because"] == ["1 section in it becomes public.", "Subscribers are not emailed."]
    assert ok(agree(admin_client, "PATCH", url, json={"is_published": True}))["is_published"]


@pytest.mark.parametrize("action", ["publish", "unpublish", "move_chapter"])
def test_a_bulk_change_names_the_chosen_ones_and_speaks_of_email_only_when_it_publishes(admin_client, chapter, action, subscriber):
    _section(admin_client, chapter, "901")
    chosen = _section(admin_client, chapter, "902", body="Text.")
    other = ok(admin_client.post(f"{URL}/chapters", json={"code_prefix": "9YY", "title": "Birds"}), 201)["id"]
    asked = admin_client.post(f"{URL}/sections/bulk-action", json={"section_ids": [chosen], "action": action, "target_chapter_id": other})
    said = asked.json()["question"]
    assert "section 902 (Dogs)" in said["title"]
    assert ("9YY" in said["title"]) == (action == "move_chapter")
    assert ("1 person" in " ".join(said["because"])) == (action == "publish")


def test_publishing_names_the_chapter_that_was_chosen(admin_client, chapter):
    other = ok(admin_client.post(f"{URL}/chapters", json={"code_prefix": "9YY", "title": "Birds"}), 201)["id"]
    for number, title, section in ((chapter, "9XX (Animals)", "901"), (other, "9YY (Birds)", "902")):
        _section(admin_client, number, section, body="Text.", is_published=True)
        ok(admin_client.patch(f"{URL}/chapters/{number}", json={"is_published": False}))
        asked = admin_client.patch(f"{URL}/chapters/{number}", json={"is_published": True})
        assert asked.json()["question"]["title"] == f"Publish chapter {title}?"


@pytest.fixture
def family(admin_client, chapter):
    """A hidden section over two published ones, a draft, and a published one under that draft. Another section is by itself."""
    top = _section(admin_client, chapter, "901", body="Text.")
    child = _section(admin_client, chapter, "901.1", body="Text.", is_published=True, parent_id=top)
    _section(admin_client, chapter, "901.11", body="Text.", is_published=True, parent_id=child)
    draft = _section(admin_client, chapter, "901.2", body="Text.", parent_id=top)
    _section(admin_client, chapter, "901.21", body="Text.", is_published=True, parent_id=draft)
    return {"top": top, "child": child, "draft": draft, "other": _section(admin_client, chapter, "902", body="Text.")}


BOTH = "2 published sections under it become public too."


@pytest.mark.parametrize(("name", "said"), [("top", BOTH), ("draft", ""), ("other", "")])
def test_publishing_a_section_counts_what_was_hidden_under_it(admin_client, family, name, said):
    asked = admin_client.patch(f"{URL}/sections/{family[name]}", json={"is_published": True})
    if name == "draft":  # The section above it is hidden still, so nothing becomes public.
        ok(asked)
        return
    assert [line for line in asked.json()["question"]["because"] if "under it" in line] == ([said] if said else [])
    assert sql("SELECT is_published FROM code_sections WHERE id = %s", family[name])[0] is False


def test_an_edit_of_a_public_section_counts_nothing_under_it(admin_client, family, subscriber):
    url = f"{URL}/sections/{family['top']}"
    ok(agree(admin_client, "PATCH", url, json={"is_published": True}))
    assert "under it" not in admin_client.patch(url, json={"body": "New text."}).json()["detail"]


def test_publishing_chosen_sections_counts_only_what_was_not_chosen(admin_client, family):
    def said(*names, nested=False):
        asked = admin_client.post(
            f"{URL}/sections/bulk-action", json={"section_ids": [family[n] for n in names], "action": "publish", "include_descendants": nested}
        ).json()["question"]
        return [line for line in asked["because"] if "under it" in line]

    assert said("top") == [BOTH]
    assert said("top", "child") == ["1 published section under it becomes public too."]
    assert said("top", "draft") == ["3 published sections under it become public too."]
    assert said("other") == said("top", nested=True) == []
    assert sql("SELECT count(*) FROM code_sections WHERE is_published")[0] == 3


def test_a_chapter_counts_only_its_own_readable_sections_and_asks_nothing_when_there_are_none(admin_client, chapter, family):
    url = f"{URL}/chapters/{chapter}"
    ok(admin_client.patch(url, json={"is_published": False}))
    ok(admin_client.patch(url, json={"is_published": True}))  # 901 is hidden, and all that is published is under it
    ok(agree(admin_client, "PATCH", f"{URL}/sections/{family['top']}", json={"is_published": True}))
    ok(admin_client.patch(url, json={"is_published": False}))
    asked = admin_client.patch(url, json={"is_published": True}).json()["question"]
    assert asked["because"] == ["3 sections in it become public.", "Subscribers are not emailed."]
