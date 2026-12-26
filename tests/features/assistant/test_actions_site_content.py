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


"""Pages, notices and blog posts written through the assistant, and what it asks a person to confirm."""

import pytest

from app import ai_assistant
from app.ai_assistant.catalog import find_tool
from tests.support.assistant import ADMIN, done, refused, sql, while_uncommitted


def card_title(tool, args):
    return find_tool(tool)[1].title(args)


@pytest.mark.parametrize("tool,flag,kind", [
    ("update_notice", "is_public", "notice"),
    ("update_blog_post", "is_published", "blog post"),
    ("update_page", "is_public", "info page"),
])
@pytest.mark.parametrize("value,verb", [(True, "Publish"), (False, "Unpublish"), (None, "Update")])
def test_a_confirmation_says_whether_the_change_publishes(tool, flag, kind, value, verb):
    args = {"title": "Paving", **({} if value is None else {flag: value})}
    assert card_title(tool, args) == f"{verb} {kind} Paving"


@pytest.mark.parametrize("args,title", [
    ({"enabled": False, "message": "Boil water"}, "Clear urgent alert banner"),
    ({"enabled": True}, "Enable urgent alert banner"),
    ({"enabled": True, "message": "Boil water"}, "Enable urgent alert banner: Boil water"),
])
def test_a_confirmation_quotes_only_an_alert_that_will_be_shown(args, title):
    assert card_title("update_urgent_alert", args) == title


def test_a_blog_post_without_text_is_saved_empty(admin_client):
    done("create_blog_post", title="Paving")
    assert sql("SELECT body FROM blog_posts WHERE title = 'Paving'") == [("",)]


def test_hidden_cards_and_cards_without_a_page_get_no_link(admin_client, monkeypatch):
    monkeypatch.setattr("app.registry.get_hidden_home_cards", lambda: {"blog"})
    links = done("search_portal_info", query="paving")["portal_links"]
    assert links["notices"] == "/notices"
    assert "blog" not in links and "pages" not in links


def test_a_second_page_can_be_created(admin_client):
    done("create_page", title="Parks")
    done("create_page", title="Water")
    assert sql("SELECT count(*) FROM city_pages WHERE title IN ('Parks', 'Water')") == [(2,)]


def test_a_page_deleted_while_being_changed_is_reported_as_not_found(admin_client):
    page = done("create_page", title="Parks")["page_id"]
    error = while_uncommitted(
        "DELETE FROM city_pages WHERE id = %s", (page,),
        lambda: refused("update_page", page_id=page, summary="Green places"),
    )
    assert error == "Page not found. Use list_pages to find the page ID or exact title."


def test_a_summary_changes_only_when_one_is_sent(admin_client):
    notice = done("create_notice", title="Paving", body="Main Street", summary="Next week")["notice_id"]
    query = "SELECT summary FROM city_notices WHERE id = %s"
    done("update_notice", notice_id=notice, body="Elm Street")
    assert sql(query, notice) == [("Next week",)]
    done("update_notice", notice_id=notice, summary="Next month")
    assert sql(query, notice) == [("Next month",)]


@pytest.mark.parametrize(("category", "named"), [
    ("news", "news post"), ("public notice", "public notice"), ("rfp", "bid / RFP"), ("job", "job posting"),
])
def test_the_notice_made_is_named_as_the_screen_names_it(admin_client, category, named):
    _, action = ai_assistant.execute_tool("create_notice", {"title": "Paving", "category": category}, ADMIN)
    assert action["summary"] == f"Created {named} (draft): Paving"
