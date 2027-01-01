"""Every switch inside a module does something, and `switched_routes.txt` states which routes it closes.

The switches are read from the modules, so a new one fails here until it is listed.
"""

import json
from pathlib import Path

import pytest

from app.modules import find_modules
from tests.support.payments import make_permit, ok, sql, uid
from tests.support.platform import operations
from tests.support.platform import outside_calls_blocked  # noqa: F401
from tests.support.questions import agree

TABLE = Path(__file__).with_name("switched_routes.txt")
WORD = "Zebrafish"
SWITCHES = {f"{m.id}.{f['key']}" for m in find_modules() for f in m.features}
MENU = [(f"{m.id}.{item['feature']}", item["section"]) for m in find_modules() for group in m.nav_groups
        for item in group.get("items", []) if item.get("feature")]

# Parts of the app that belong to no module. Leaving them out saves time; anything new is tried.
WITHOUT_SWITCHES = {"audit", "auth", "backup", "branding", "change-password", "docs", "integrations", "login", "logout", "modules",
                    "password-reset", "platform", "register", "system", "users"}


def _read_table():
    routes, section = {}, None
    for line in TABLE.read_text(encoding="utf-8").splitlines():
        if line.startswith("["):
            section = line.strip("[]")
            routes[section] = set()
        elif line and not line.startswith("#"):
            routes[section].add(line)
    return routes


ROUTES = _read_table()


def flip(on, *switches):
    for switch in switches:
        module, key = switch.split(".")
        sql("UPDATE core_modules SET enabled = TRUE, features = COALESCE(features, '{}'::jsonb) || %s::jsonb WHERE module_id = %s RETURNING 1",
            json.dumps({key: on}), module)


@pytest.fixture(autouse=True)
def experimental_switches_available(monkeypatch):
    monkeypatch.setenv("ENABLE_EXPERIMENTAL_FEATURES", "true")


def _closed(res) -> bool:
    return res.status_code in (403, 404) and any(words in res.text for words in ('" is disabled', "inspections are disabled", "is not enabled"))


def test_each_route_a_switch_closes_is_listed(api_app, admin_client, outside_calls_blocked):  # noqa: F811
    flip(False, *SWITCHES)
    ops = operations(api_app, "GET", "POST", "PUT", "PATCH", "DELETE")
    closed = {op.name for op in ops if op.path.split("/")[2] not in WITHOUT_SWITCHES and _closed(op.send(admin_client))}
    assert closed == set().union(*ROUTES.values())


@pytest.mark.parametrize("switch", sorted(ROUTES))
def test_a_switch_closes_its_own_routes_and_no_others(api_app, admin_client, outside_calls_blocked, switch):  # noqa: F811
    ops = {op.name: op for op in operations(api_app, "GET", "POST", "PUT", "PATCH", "DELETE")}
    others = set().union(*(names for other, names in ROUTES.items() if other != switch and other.split(".")[0] == switch.split(".")[0]))
    flip(True, *SWITCHES)
    flip(False, switch)
    both_needed = {"GET /api/permits/inspections/queue"}  # open while either of its two switches is on
    assert {name for name in ROUTES[switch] - both_needed if not _closed(ops[name].send(admin_client))} == set()
    assert {name for name in others if _closed(ops[name].send(admin_client))} == set()


@pytest.mark.parametrize(("switch", "section"), MENU)
def test_a_switch_takes_its_page_off_the_menu(admin_client, switch, section):
    def shown():
        modules = ok(admin_client.get("/api/modules"))["modules"]
        return section in [item["section"] for m in modules for group in m["nav_groups"] for item in group["items"]]

    flip(True, switch)
    assert shown()
    flip(False, switch)
    assert not shown()


# What a switch hides on pages that stay open. Each makes something with WORD in it and gives what then looks for it.

def _found(visitor):
    return any(WORD in r["title"] for r in ok(visitor.get("/api/public/search", params={"q": WORD}))["results"])


def _previewed(visitor, link):
    return WORD in visitor.get("/api/public/share-card", params={"path": link}).text


def _figure(visitor, label):
    return next(m["value"] for m in ok(visitor.get("/api/public/transparency"))["metrics"] if m["label"] == label) > 0


def _blog(admin, visitor):
    category = ok(admin.post("/api/blog/categories", json={"name": f"News {uid()}"}), 201)["id"]
    body = {"category_id": category, "title": WORD, "body": "Text", "is_published": True}
    link = f"/blog/{ok(agree(admin, "POST", '/api/blog/posts', json=body), 201)['slug']}"
    return lambda: (_found(visitor), _previewed(visitor, link))


def _notice(category):
    def make(admin, visitor):
        body = {"title": WORD, "category": category, "summary": "s", "body": "b", "is_published": True}
        number = ok(agree(admin, "POST", "/api/notices", json=body), 201)["id"]
        return lambda: (_found(visitor), _previewed(visitor, f"/notices/{number}"), _figure(visitor, "Open RFPs / Bids & Jobs"),
                        WORD in visitor.get("/api/notices/public").text)
    return make


def _resource(admin, visitor):
    ok(admin.post("/api/directory/resources", json={"name": WORD}), 201)
    return lambda: (_found(visitor), WORD in visitor.get("/api/directory/public").text)


def _facility(admin, visitor):
    ok(admin.post("/api/calendar/facilities", json={"name": WORD}), 201)
    return lambda: (WORD in visitor.get("/api/calendar/public").text,)


def _records_request(admin, visitor):
    body = {"subject": WORD, "requester_name": "Pat", "requester_email": "pat@example.com", "description": "All of them"}
    ok(visitor.post("/api/records/requests/public", json=body), 201)
    return lambda: (ok(visitor.get("/api/public/performance"))["summary"]["foia"]["total_requests"] > 0,
                    WORD in admin.get("/api/notifications/pending").text)


def _work_order(admin, visitor):
    ok(admin.post("/api/complaints/work-orders", json={"location": WORD, "description": "A pothole"}), 201)
    return lambda: (WORD in admin.get("/api/notifications/pending").text,)


def _public_assistant(admin, visitor):
    return lambda: (ok(visitor.get("/api/ai/public/status"))["enabled"],)


def _permit_check(name):
    def make(admin, visitor):
        permit = make_permit(admin, admin)["id"]
        return lambda: (ok(admin.get(f"/api/ai/permits/{permit}/reviews"))["checks"][name],)
    return make


def _attachment_reading(admin, visitor):
    from app.modules.permits.handlers import document_reading_off

    return lambda: (document_reading_off() is None,)


def _inspection_queue(admin, visitor):
    flip(False, "permits.inspections")
    return lambda: (admin.get("/api/permits/inspections/queue").status_code == 200,)


HIDES = {
    "ai_assistant.permit_code_check": _permit_check("code_check"),
    "ai_assistant.permit_completeness_check": _permit_check("completeness"),
    "ai_assistant.permit_document_reading": _attachment_reading,
    "ai_assistant.public_front_page": _public_assistant,
    "communications.bids": _notice("bid"),
    "communications.blog": _blog,
    "communications.jobs": _notice("job"),
    "communications.resources": _resource,
    "complaints.work_orders": _work_order,
    "permits.field_inspector": _inspection_queue,
    "records.foia_requests": _records_request,
    "reservations.reservations": _facility,
}


@pytest.mark.parametrize("switch", sorted(HIDES))
def test_a_switch_hides_what_belongs_to_it_on_shared_pages(admin_client, anon_client, switch):
    flip(True, *SWITCHES)
    look = HIDES[switch](admin_client, anon_client)
    assert set(look()) == {True}
    flip(False, switch)
    assert set(look()) == {False}


def test_every_switch_is_tested():
    menu_only = {"permits.renewals"}  # its two pages: MENU tries them
    assert menu_only <= {switch for switch, _ in MENU}
    assert set(ROUTES) | set(HIDES) | menu_only == SWITCHES, "Add a new switch to switched_routes.txt, or to HIDES if it closes no route"
