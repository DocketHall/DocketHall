"""The public search finds what holds every word typed, parks and photo albums too, and opens the item itself."""

from tests.support.agendas import finalize, make_agenda
from tests.support.payments import ok, sql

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
        ok(admin_client.post(f"/api/{path}", json=body), 201)
    assert found(anon_client, "lakefront kayak racks") == {
        ("City Info", "Kayak storage"), ("Notice / News", "Lakefront work"), ("Form", "Kayak survey"),
        ("Calendar", "Racks meeting"),
    }
    assert found(anon_client, "lakefront kayak skates") == set()


def test_a_page_notice_and_form_result_opens_that_item(admin_client, anon_client):
    page = ok(admin_client.post("/api/pages", json={"title": "Zebrafish page"}), 201)
    notice = ok(admin_client.post("/api/notices", json={"title": "Zebrafish notice"}), 201)
    form = ok(admin_client.post("/api/forms", json={"title": "Zebrafish form", "fields": [{"label": "Note"}]}), 201)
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
