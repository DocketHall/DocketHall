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


"""Sections the city hides from its home page, and modules it turns off, are closed to visitors everywhere."""

import pytest

from tests.support.agendas import finalize, make_agenda
from tests.support.payments import ok, sql, uid
from tests.support.platform import operations, picture, sign_up
from tests.support.platform import nothing_leaves_this_computer, outside_calls_blocked  # noqa: F401
from tests.support.questions import agree

WORD = "Zebrafish"

# What visitors can still ask for when every section is hidden: signing in, paying, signed links, the frame of the
# site, and routes that look at each file themselves (tested below). Check a new route before adding it here.
ALWAYS_OPEN = """
    GET /api/agendas/public/{agenda_id}/documents/{doc_id}/file
    GET /api/agendas/public/speaker-signups/cancel
    POST /api/agendas/public/speaker-signups/cancel
    POST /api/ai/public/command/stream
    GET /api/ai/public/status
    GET /api/auth/o365/callback
    GET /api/auth/o365/confirmed
    GET /api/auth/o365/login
    GET /api/auth/sso-providers
    GET /api/branding
    GET /api/branding/hero
    GET /api/branding/logo
    GET /api/codification/images/{section_id}/{filename}
    GET /api/codification/sections/{section_id}/pdf
    GET /api/complaints/documents/{doc_id}/download
    GET /api/complaints/settings
    POST /api/complaints/{complaint_id}/documents
    POST /api/demo-login
    POST /api/docs/feedback
    GET /api/docs/public
    GET /api/gallery/public/photos/{photo_id}/image
    GET /api/health
    POST /api/logout
    GET /api/modules/public
    POST /api/password-reset/check
    POST /api/password-reset/confirm
    POST /api/password-reset/request
    POST /api/payments/checkout
    GET /api/payments/config
    DELETE /api/mcp
    GET /api/mcp
    GET /api/payments/public/bills/{reference_number}/receipt.pdf
    POST /api/payments/verify-session
    POST /api/payments/webhook
    GET /api/pdf/public/accessibility-contact
    GET /api/pdf/public/archive
    GET /api/pdf/public/archive/{source_type}/{source_id}/file
    GET /api/pdf/public/companions
    GET /api/pdf/public/companions/{source_type}/{source_id}
    POST /api/pdf/public/remediation-requests
    GET /api/permits/public/verify
    GET /api/public/search
    GET /api/public/share-card
    POST /api/register
    GET /api/ready
    GET /api/subscriptions/bulletins/{slug}
    GET /api/subscriptions/confirm
    POST /api/subscriptions/confirm
    POST /api/subscriptions/subscribe
    GET /api/subscriptions/topics
    GET /api/subscriptions/unsubscribe
    POST /api/subscriptions/unsubscribe
    POST /api/utilities/mail-webhook
"""


def hide(*cards):
    sql("INSERT INTO site_settings (id) VALUES (1) ON CONFLICT DO NOTHING")
    sql("UPDATE site_settings SET home_hidden_cards = to_jsonb(%s::text[])", list(cards))


def all_cards():
    from app import registry

    return [*registry.public_card_modules(), "transparency"]


def test_hiding_every_section_closes_every_public_route(api_app, anon_client):
    ops = operations(api_app, "GET", "POST", "PUT", "PATCH", "DELETE")
    public = [op for op in ops if op.send(anon_client).status_code != 401 and not op.path.startswith("/api/platform/")]
    hide(*all_cards())
    still_open = set()
    for op in public:
        res = op.send(anon_client)
        if not (res.status_code == 404 and "is disabled" in res.text):
            still_open.add(op.name)
    assert still_open == {line.strip() for line in ALWAYS_OPEN.strip().splitlines()}


def _page(admin):
    slug = ok(agree(admin, "POST", "/api/pages", json={"title": WORD, "body": "Text"}), 201)["slug"]
    return f"/pages/{slug}", []


def _notice(admin):
    number = ok(agree(admin, "POST", "/api/notices", json={"title": WORD, "category": "bid"}), 201)["id"]
    return f"/notices/{number}", []


def _post(admin):
    category = ok(admin.post("/api/blog/categories", json={"name": f"News {uid()}"}), 201)["id"]
    body = {"category_id": category, "title": WORD, "body": "Text", "is_published": True}
    return f"/blog/{ok(agree(admin, "POST", '/api/blog/posts', json=body), 201)['slug']}", []


def _form(admin):
    return f"/forms/{ok(agree(admin, 'POST', '/api/forms', json={'title': WORD, 'fields': [{'label': 'Note'}]}), 201)['id']}", []


def _contact(admin):
    ok(admin.post("/api/directory/contacts", json={"name": WORD}), 201)
    return "", []


def _agenda(admin):
    number = make_agenda(admin, "Budget", title=WORD)["id"]
    finalize(admin, number)
    return f"/agendas/{number}", [f"/api/agendas/public/{number}/speakers", f"/api/agendas/public/{number}/live-board"]


def _code(admin):
    chapter = ok(admin.post("/api/codification/chapters", json={"code_prefix": uid(), "title": "Animals", "is_published": True}), 201)["id"]
    section = ok(agree(admin, "POST", "/api/codification/sections", json={
        "chapter_id": chapter, "section_number": "1-1", "title": WORD, "body": "Text", "is_published": True}), 201)["id"]
    image = ok(admin.post(f"/api/codification/sections/{section}/images", files={"file": ("p.png", picture(), "image/png")}))["url"]
    return "", [f"/api/codification/sections/{section}/pdf", image]


def _record(admin):
    ok(agree(admin, "POST", "/api/records", json={"title": WORD, "is_public": True}), 201)
    return "", []


def _event(admin):
    ok(admin.post("/api/calendar/events", json={"title": WORD, "event_date": "2030-06-01"}), 201)
    return "", []


def _program(admin):
    ok(admin.post("/api/calendar/programs", json={"title": WORD, "start_date": "2099-06-01", "capacity": 5}), 201)
    return "", ["/api/calendar/programs/public"]


def _permit_type(admin):
    kind = ok(admin.post("/api/permits/admin/types", json={"name": WORD}), 201)["id"]
    ok(admin.post("/api/permits/admin/uses", json={"permit_type_id": kind, "name": "New"}), 201)
    return "", []


SECTIONS = {
    "pages": _page, "notices": _notice, "blog": _post, "forms": _form, "directory": _contact, "agendas": _agenda,
    "codification": _code, "records": _record, "calendar": _event, "permits": _permit_type,
}


@pytest.mark.parametrize("card", SECTIONS)
def test_a_hidden_section_is_gone_from_search_previews_and_its_own_pages(admin_client, anon_client, card):
    link, pages = SECTIONS[card](admin_client)

    def seen():
        found = any(WORD in r["title"] for r in ok(anon_client.get("/api/public/search", params={"q": WORD}))["results"])
        previewed = WORD in anon_client.get("/api/public/share-card", params={"path": link}).text if link else found
        return found, previewed, *(anon_client.get(p).status_code for p in pages)

    assert seen() == (True, True, *[200] * len(pages))
    hide(card)
    assert seen() == (False, False, *[404] * len(pages))


def test_hiding_reservations_closes_the_public_program_list(admin_client, anon_client):
    _, pages = _program(admin_client)
    assert [anon_client.get(p).status_code for p in pages] == [200]
    hide("reservations")
    assert [anon_client.get(p).status_code for p in pages] == [404]


def test_a_module_that_is_off_hides_its_section(admin_client):
    from app import registry

    still_shown = []
    for card, module in registry.public_card_modules().items():
        assert registry.is_public_card_enabled(card)
        sql("UPDATE core_modules SET enabled = FALSE WHERE module_id = %s", module)
        if registry.is_public_card_enabled(card):
            still_shown.append(card)
        sql("UPDATE core_modules SET enabled = TRUE WHERE module_id = %s", module)
    assert still_shown == []


def test_a_photo_stays_open_while_any_section_can_show_it(admin_client, anon_client):
    album = ok(admin_client.post("/api/gallery/albums", json={"title": "Parks"}), 201)["id"]
    photo = ok(admin_client.post(f"/api/gallery/albums/{album}/photos", data={"alt_text": "A park"},
                                 files={"file": ("p.png", picture(), "image/png")}), 201)["id"]
    url = f"/api/gallery/public/photos/{photo}/image"
    hide("gallery", "blog")
    assert anon_client.get(url).status_code == 200
    hide("gallery", "blog", "pages")
    assert anon_client.get(url).status_code == 404
    assert admin_client.get(url).status_code == 200


def test_complaint_settings_of_a_hidden_section_are_only_for_staff(admin_client, anon_client, applicant_client):
    url = "/api/complaints/settings"
    assert anon_client.get(url).status_code == 200
    hide("complaints")
    clerk, chooser = sign_up("non_admin_staff", "complaints.manage"), sign_up("non_admin_staff", "complaints.settings")
    clients = (anon_client, applicant_client, clerk, chooser, admin_client)
    assert [c.get(url).status_code for c in clients] == [404, 404, 200, 200, 200]
