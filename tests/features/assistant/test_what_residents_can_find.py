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


"""What the public assistant can find, and what stays with staff."""

import json

import pytest

from tests.support.assistant import ADMIN, PUBLIC, done, plain, refused, run, sql, staff

pytestmark = pytest.mark.usefixtures("admin_client")

DATED = {
    "live": "TRUE, now() - interval '1 day', NULL",
    "scheduled": "TRUE, now() + interval '2 days', NULL",
    "expired": "TRUE, now() - interval '9 days', CURRENT_DATE - 3",
    "draft": "FALSE, now() - interval '1 day', NULL",
}


def found(tool, user=PUBLIC, **args):
    text = json.dumps(done(tool, user, **args))
    return {name for name in (*DATED, "shown", "hidden") if f"Zebra {name}" in text}


@pytest.fixture()
def dated_content():
    category = sql("INSERT INTO blog_categories (slug, name) VALUES ('z', 'Z') RETURNING id")[0][0]
    secret = sql("INSERT INTO blog_categories (slug, name, is_public) VALUES ('s', 'S', FALSE) RETURNING id")[0][0]
    for name, values in DATED.items():
        sql(f"INSERT INTO city_notices (title, is_published, publish_at, expires_at) VALUES ('Zebra {name}', {values})")
        sql(f"INSERT INTO blog_posts (category_id, slug, title, is_published, publish_at, expires_at) VALUES ({category}, '{name}', 'Zebra {name}', {values})")
    sql(f"INSERT INTO blog_posts (category_id, slug, title, is_published) VALUES ({secret}, 'hidden', 'Zebra hidden', TRUE)")


@pytest.mark.parametrize("tool,args", [
    ("list_notices", {}), ("list_notices", {"search": "Zebra", "status": "draft"}),
    ("list_blog_posts", {}), ("list_blog_posts", {"search": "Zebra", "status": "draft"}),
])
def test_notices_and_posts_are_found_only_while_they_are_published(dated_content, tool, args):
    assert found(tool, **args) == {"live"}
    assert found(tool, ADMIN, search="Zebra") >= set(DATED)


@pytest.mark.parametrize("card,key", [("notices", "notices"), ("blog", "blog_posts"), ("pages", "pages"), ("directory", "faqs")])
def test_the_portal_search_follows_publishing_and_hidden_sections(dated_content, card, key):
    for shown in (True, False):
        name = "Zebra " + ("shown" if shown else "hidden")
        sql("INSERT INTO city_pages (slug, title, is_public) VALUES (%s, %s, %s)", name[6:], name, shown)
        sql("INSERT INTO city_faqs (question, answer, is_public) VALUES (%s, 'a', %s)", name, shown)

    def names(user):
        text = json.dumps(done("search_portal_info", user, query="Zebra")[key])
        return {n for n in (*DATED, "shown", "hidden") if f"Zebra {n}" in text}

    dated = key in ("notices", "blog_posts")
    assert names(PUBLIC) == ({"live"} if dated else {"shown"})
    assert names(ADMIN) > names(PUBLIC)
    others = staff(*{f"{c}.manage" for c in ("notices", "blog", "pages", "directory")} - {f"{card}.manage"})
    assert names(others) == names(PUBLIC)
    sql("UPDATE site_settings SET home_hidden_cards = %s::jsonb WHERE id = 1", f'["{card}"]')
    assert names(PUBLIC) == names(others) == set()
    assert names(staff(f"{card}.manage")) == names(ADMIN) != set()


@pytest.fixture()
def code():
    """Zebra sections: one published, and one under each kind of unpublished ancestor."""
    def chapter(prefix, published=True):
        return sql("INSERT INTO code_chapters (code_prefix, title, is_published) VALUES (%s, 'C', %s) RETURNING id", prefix, published)[0][0]

    def section(chapter_id, number, title, parent=None, published=True):
        return sql(
            "INSERT INTO code_sections (chapter_id, parent_id, section_number, title, body, is_published) "
            "VALUES (%s, %s, %s, %s, 'Striped', %s) RETURNING id", chapter_id, parent, number, title, published)[0][0]

    open_chapter = chapter("Z1")
    section(open_chapter, "Z-1", "Zebra shown")
    draft = section(open_chapter, "Z-2", "Zebra hidden", published=False)
    child = section(open_chapter, "Z-3", "Zebra hidden", parent=draft)
    section(open_chapter, "Z-4", "Zebra hidden", parent=child)
    section(chapter("Z2", published=False), "Z-5", "Zebra hidden")


def test_city_code_under_an_unpublished_part_is_not_found(code):
    assert found("search_city_code", query="zebra") == found("search_city_code", query="") == {"shown"}
    assert found("get_city_code_section", section_number="Z-1") == {"shown"}
    for number in ("Z-2", "Z-3", "Z-4", "Z-5"):
        assert "not found" in refused("get_city_code_section", PUBLIC, section_number=number), number
        assert "not found" in refused("get_city_code_section", PUBLIC, section_number=number.lower()), number
        assert plain(done("get_city_code_section", section_number=number)["body"]) == "Striped"


def test_private_and_expired_records_are_not_found():
    for title, public, unpublish, expires in (
        ("Zebra shown", True, True, "2099-01-01"), ("Zebra live", True, False, "2020-01-01"),
        ("Zebra expired", True, True, "2020-01-01"), ("Zebra hidden", False, False, ""),
    ):
        sql("INSERT INTO repository_documents (title, notes, is_public, auto_unpublish_on_expire, expiration_date) "
            "VALUES (%s, 'internal note', %s, %s, %s)", title, public, unpublish, expires)
    viewer = staff("records.view")
    for user in (PUBLIC, viewer):
        for query in ("zebra", ""):
            assert found("search_records", user, query=query) == {"shown", "live"}
            assert "internal note" not in json.dumps(run("search_records", user, query=query))
        assert done("search_records", user, query="internal note")["records"] == []
    assert found("search_records", ADMIN, query="internal") == {"shown", "live", "expired", "hidden"}


def test_only_public_open_forms_events_and_contacts_are_found():
    sql("INSERT INTO city_forms (slug, title, is_public, closes_at, forward_emails) VALUES "
        "('a', 'Zebra shown', TRUE, NULL, 'clerk@example.com'), ('b', 'Zebra hidden', FALSE, NULL, ''), "
        "('c', 'Zebra expired', TRUE, CURRENT_DATE - 3, '')")
    sql("INSERT INTO calendar_events (title, event_date, is_public) VALUES "
        "('Zebra shown', '2099-01-01', TRUE), ('Zebra hidden', '2099-01-01', FALSE)")
    sql("INSERT INTO city_directory_entries (name, is_public) VALUES ('Zebra shown', TRUE), ('Zebra hidden', FALSE)")
    for tool, args in (("list_forms", {"query": "zebra"}), ("list_calendar_events", {}),
                       ("list_calendar_events", {"from_date": "2098-01-01"}), ("search_directory", {"query": "zebra"})):
        assert found(tool, **args) == {"shown"}, tool
        assert "hidden" in found(tool, ADMIN, **args), tool
    assert "clerk@example.com" not in json.dumps(run("list_forms", PUBLIC))


def test_staff_without_case_access_see_only_complaints_they_filed():
    sql("INSERT INTO users (id, username, password_hash) VALUES (77, 'pat', ''), (78, 'sam', '')")
    sql("INSERT INTO complaints (complaint_number, complainant_user_id, complainant_name, conduct_description, is_anonymous) VALUES "
        "('CMP-2027-0001', 77, 'Pat', 'Zebra shown', FALSE), ('CMP-2027-0002', 78, 'Sam', 'Zebra hidden', FALSE), "
        "('CMP-2027-0003', 78, 'Lee', 'Zebra live', TRUE)")
    sql("INSERT INTO complaint_documents (complaint_id, filename, object_key, is_confidential) "
        "SELECT id, 'secret.jpg', 'k', TRUE FROM complaints")
    clerk = {**staff("complaints.log"), "id": 77}
    assert found("list_complaints", clerk) == {"shown"}
    assert "not found" in refused("get_complaint_details", clerk, complaint_number="CMP-2027-0002")
    own = done("get_complaint_details", clerk, complaint_number="cmp-2027-1")["complaint"]
    assert own["complainant_name"] == "[Redacted]" and own["documents"] == []
    seen = done("get_complaint_details", ADMIN, complaint_number="CMP-2027-0002")["complaint"]
    assert "Sam" in seen["complainant_name"] and len(seen["documents"]) == 1
    assert done("get_complaint_details", ADMIN, complaint_number="CMP-2027-0003")["complaint"]["complainant_name"] == "[Redacted]"


def test_files_of_private_and_expired_records_stay_with_records_managers(monkeypatch):
    from app import storage

    class Client:
        def get_object(self, *_args):
            raise RuntimeError("no storage here")

    monkeypatch.setattr(storage, "get_storage_client", Client)
    files = {}
    for title, public, expires in (("shown", True, "2099-01-01"), ("expired", True, "2020-01-01"), ("hidden", False, "")):
        doc = sql("INSERT INTO repository_documents (title, is_public, auto_unpublish_on_expire, expiration_date) "
                  "VALUES (%s, %s, TRUE, %s) RETURNING id", title, public, expires)[0][0]
        files[title] = sql("INSERT INTO repository_files (document_id, filename, object_key) VALUES (%s, 'a.txt', 'k') RETURNING id", doc)[0][0]
    viewer = staff("records.view")
    # A record the reader may open gets as far as storage.
    assert {t: "Unable to read" in refused("read_record_file", viewer, file_id=f) for t, f in files.items()} == {
        "shown": True, "expired": False, "hidden": False,
    }
    assert all("Unable to read" in refused("read_record_file", file_id=f) for f in files.values())


def test_a_record_whose_expiry_cannot_be_read_is_hidden_as_on_the_website(anon_client, monkeypatch):
    from app import storage

    def unavailable():
        raise RuntimeError("no storage here")

    monkeypatch.setattr(storage, "get_storage_client", unavailable)
    files = {}
    for name, unpublish in (("shown", False), ("hidden", True)):
        doc = sql("INSERT INTO repository_documents (title, is_public, auto_unpublish_on_expire, expiration_date) "
                  "VALUES (%s, TRUE, %s, 'when it ends') RETURNING id", f"Zebra {name}", unpublish)[0][0]
        files[name] = sql("INSERT INTO repository_files (document_id, filename, object_key) VALUES (%s, 'a.txt', 'k') RETURNING id", doc)[0][0]
    website = anon_client.get("/api/records/public")
    assert website.status_code == 200 and "Zebra shown" in website.text and "Zebra hidden" not in website.text
    for user in (PUBLIC, staff("records.view")):
        assert found("search_records", user, query="zebra") == found("search_records", user, query="") == {"shown"}
    assert found("search_records", ADMIN, query="zebra") == {"shown", "hidden"}
    viewer = staff("records.view")
    assert "Unable to read" in refused("read_record_file", viewer, file_id=files["shown"])
    assert "not found" in refused("read_record_file", viewer, file_id=files["hidden"])
    assert "Unable to read" in refused("read_record_file", file_id=files["hidden"])
