"""The public search finds what holds every word typed, parks and photo albums too, and opens the item itself."""

import pytest

from app.values.civic_time import city_today
from tests.support.agendas import finalize, make_agenda
from tests.support.payments import ok, sql
from tests.support.questions import agree

SEARCH = "/api/public/search"


def search(client, words):
    return ok(client.get(SEARCH, params={"q": words}))["results"]


def found(client, words):
    return {(r["module_label"], r["title"]) for r in search(client, words)}


def test_every_word_is_found_in_any_order_and_across_fields(admin_client, anon_client):
    add = [
        ("pages", {"title": "Kayak storage", "summary": "Lakefront", "body": "Racks are rented by the season"}),
        ("notices", {"title": "Lakefront work", "body": "Kayak racks close in November"}),
        ("forms", {"title": "Kayak survey", "description": "About the lakefront racks", "fields": [{"label": "Note"}]}),
        ("calendar/events", {"title": "Racks meeting", "description": "Kayak owners", "location": "Lakefront",
                             "event_date": "2031-05-01", "is_public": True}),
    ]
    for path, body in add:
        ok(agree(admin_client, "POST", f"/api/{path}", json=body), 201)
    assert found(anon_client, "lakefront kayak racks") == {
        ("City Info", "Kayak storage"), ("Notice / News", "Lakefront work"), ("Form", "Kayak survey"),
        ("Calendar", "Racks meeting"),
    }
    assert found(anon_client, "lakefront kayak skates") == set()


def test_a_page_notice_and_form_result_opens_that_item(admin_client, anon_client):
    page = ok(agree(admin_client, "POST", "/api/pages", json={"title": "Zebrafish page", "body": "Text"}), 201)
    notice = ok(agree(admin_client, "POST", "/api/notices", json={"title": "Zebrafish notice"}), 201)
    form = ok(agree(admin_client, "POST", "/api/forms", json={"title": "Zebrafish form", "fields": [{"label": "Note"}]}), 201)
    opened = {r["module_label"]: r["slug"] for r in search(anon_client, "zebrafish")}
    assert opened == {"City Info": page["slug"], "Notice / News": str(notice["id"]), "Form": str(form["id"])}


def test_parks_and_places_are_found(admin_client, anon_client):
    place = {"name": "Otter Landing", "address": "1 Shore Road", "amenities": "Boat launch"}
    ok(admin_client.post("/api/directory/locations", json=place), 201)
    ok(admin_client.post("/api/directory/locations", json={"name": "Otter Depot", "is_public": False}), 201)
    assert found(anon_client, "otter launch") == {("Location", "Otter Landing")}
    assert found(anon_client, "otter") == {("Location", "Otter Landing")}


def test_photo_albums_are_found_by_their_words_or_a_photos(admin_client, anon_client):
    def album(title, **more):
        return ok(admin_client.post("/api/gallery/albums", json={"title": title, **more}), 201)

    def photo(album_id, title, **more):
        sql(
            "INSERT INTO photo_items (album_id, title, alt_text, object_key, is_published) VALUES (%s, %s, 'x', 'k', %s)",
            album_id, title, more.get("is_published", True),
        )

    summer = album("Summer Festival", description="Lakefront fireworks")
    photo(summer["id"], "Canoe parade")
    photo(summer["id"], "Hidden juggler", is_published=False)
    album("Private Canoe Album", is_public=False)
    [hit] = search(anon_client, "fireworks festival")
    assert (hit["module_label"], hit["title"], hit["tab"], hit["slug"]) == ("Photo Album", "Summer Festival", "gallery", summer["slug"])
    assert found(anon_client, "canoe") == {("Photo Album", "Summer Festival")}
    assert found(anon_client, "juggler") == set()


def test_an_agenda_is_found_by_words_of_one_item_in_any_order(admin_client, anon_client):
    number = make_agenda(admin_client, title="June meeting")["id"]
    ok(admin_client.post(f"/api/agendas/{number}/items", json={"title": "Dock repairs", "description": "Replace the pontoon"}), 201)
    finalize(admin_client, number)
    assert found(anon_client, "pontoon dock") == {("Agenda", "June meeting")}


def one(query, *params):
    return sql(query + " RETURNING id", *params)[0]


def add_post(title, public):
    category = one("INSERT INTO blog_categories (slug, name) VALUES (%s, %s)", f"c-{title}", title)
    one("INSERT INTO blog_posts (category_id, slug, title, is_published) VALUES (%s, %s, %s, %s)", category, title, title, public)


# Each place a result can come from: its label, and how to add an entry that the public may or may not see.
SOURCES = {
    "City Info": lambda title, public: one(
        "INSERT INTO city_pages (slug, title, is_public) VALUES (%s, %s, %s)", title, title, public),
    "Quick Link": lambda title, public: one(
        "INSERT INTO city_quick_links (label, url, is_public) VALUES (%s, '/x', %s)", title, public),
    "Blog Post": add_post,
    "Directory": lambda title, public: one(
        "INSERT INTO city_directory_entries (name, is_public) VALUES (%s, %s)", title, public),
    "FAQ": lambda title, public: one("INSERT INTO city_faqs (question, is_public) VALUES (%s, %s)", title, public),
    "Community Resource": lambda title, public: one(
        "INSERT INTO city_community_resources (name, is_public) VALUES (%s, %s)", title, public),
    "Location": lambda title, public: one("INSERT INTO city_locations (name, is_public) VALUES (%s, %s)", title, public),
    "Board / Commission": lambda title, public: one(
        "INSERT INTO city_board_members (board_name, is_public) VALUES (%s, %s)", title, public),
    "Calendar": lambda title, public: one(
        "INSERT INTO calendar_events (title, event_date, is_public) VALUES (%s, '2031-05-01', %s)", title, public),
    "Public Record": lambda title, public: one(
        "INSERT INTO repository_documents (title, is_public) VALUES (%s, %s)", title, public),
}


@pytest.mark.parametrize("label", SOURCES)
def test_only_public_entries_that_hold_the_word_are_found(anon_client, label):
    SOURCES[label]("Marmot open", True)
    SOURCES[label]("Marmot closed", False)
    assert found(anon_client, "marmot") == {(label, "Marmot open")}
    assert found(anon_client, "wombat") == set()


def test_only_permits_that_can_be_applied_for_are_found(anon_client):
    def kind(name, active):
        return one("INSERT INTO permit_types (name, is_active) VALUES (%s, %s)", name, active)

    def use(type_id, name, active):
        one("INSERT INTO permit_uses (permit_type_id, name, is_active) VALUES (%s, %s, %s)", type_id, name, active)

    fences = kind("Marmot fences", True)
    use(fences, "Tall", True)
    use(fences, "Short", False)
    use(kind("Marmot sheds", False), "Any", True)
    assert found(anon_client, "marmot") == {("Permit", "Marmot fences — Tall")}
    assert found(anon_client, "wombat") == set()


def test_an_album_is_found_only_by_its_own_photos_that_are_showing(anon_client):
    def album(title):
        return one("INSERT INTO photo_albums (slug, title, is_public) VALUES (%s, %s, TRUE)", title, title)

    def photo(album_id, title, publish="now()", expires=None):
        one("INSERT INTO photo_items (album_id, title, alt_text, object_key, is_published, publish_at, expires_at) "
            f"VALUES (%s, %s, 'x', 'k', TRUE, {publish}, %s)", album_id, title, expires)

    spring, autumn = album("Spring"), album("Autumn")
    photo(spring, "Marmot waking", expires=city_today())  # still showing on its last day
    photo(autumn, "Badger", publish="now()")
    photo(autumn, "Marmot sleeping", publish="now() + interval '1 day'")
    assert found(anon_client, "marmot") == {("Photo Album", "Spring")}
