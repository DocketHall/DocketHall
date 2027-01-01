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

"""Walking every route of the app, every file it stores, other cities, and requests that overlap."""
"""Real records of other people and of other cities: every route that names one refuses those it is not for.

`one_of_each.py` says what each name in a route's address stands for and makes the records.
"""

import re
from contextlib import contextmanager

import pytest
from psycopg import sql as names

from tests.platform.test_route_access import MARKS, WHO, _all_permissions
from tests.support.complaints import attach, file_complaint, say
from tests.support.ids_in_requests import ANYONE_MAY_NAME, SAME_ANSWER, ids_in, with_ids
from tests.support.one_of_each import PDF_SOURCES, add, kinds_named, one_of_each, open_everything, publish, requests_that_say_enough, start_numbers_at
from tests.support.payments import ok, sql
from tests.support.platform import MISSING_ID, another_city, browser, operations, sign_up, stored
from tests.support.platform import outside_calls_blocked  # noqa: F401
from tests.support.questions import agree

# These name a setting that every city has, or a city itself, and not a record that belongs to someone.
NOT_RECORDS = {
    "GET /api/integrations/notifications/{module_id}", "PUT /api/integrations/notifications/{module_id}",
    "PATCH /api/modules/admin/{module_id}", "PATCH /api/sla/rules/{rule_key}", "PATCH /api/platform/tenants/{slug}",
}
# Answers only about a form that has closed, and the one made here is open: see test_answering_forms.py.
ONLY_CLOSED = {"GET /api/forms/public/{form_id}/closed"}
# Whoever has one of these numbers may use it, signed in or not. Guessing them is limited: see test_lookup_limits.py.
KNOWN_BY_NUMBER = {"order_number", "reference_number", "request_number"}
# Asked before the other changes, because one of those settles what these need to be still open.
FIRST = {"DELETE /api/my-account/addresses/{address_id}/verification", "POST /api/calendar/spots/orders/{order_id}/release"}
# Times, numbers of records and random names, which differ from one request to the next
NUMBERS = re.compile(r"\d{4}-\d\d-\d\d[T\d:.+-]*|[0-9a-fA-F]{8,}|\d{3,}")
# Asked after the others, because these move away what the others name.
THEN = {"POST /api/agendas/backlog/{item_id}/assign", "POST /api/agendas/council/submissions/{sub_id}/accept",
        "POST /api/agendas/{agenda_id}/items/{item_id}/move"}
ANY_SOURCE = {"source_type": "agenda_document", "source_id": 1}


@pytest.fixture()
def routes(api_app, monkeypatch):
    monkeypatch.setenv("APP_BASE_URL", "https://city.example.com")
    return [op for op in operations(api_app, "GET", "POST", "PUT", "PATCH", "DELETE") if op.names and op.name not in NOT_RECORDS | ONLY_CLOSED]


class Request:
    """A route's request about one record, and the same about a record that nobody has."""

    def __init__(self, op, values, said):
        self.op, self.said, self.name = op.at(values), said, f"{op.method} {op.at(values).path}"
        self.nobodys = op.at({name: value if name == "source_type" else MISSING_ID if isinstance(value, int) else "nobody" for name, value in values.items()})

    def answer(self, client, op=None):
        try:
            res = (op or self.op).send(client, **self.said)
        except Exception as exc:  # the test client passes on what a visitor would see as a server error
            return 500, repr(exc)
        return res.status_code, res.text

    def refused(self, client, answer):
        """Whether the answer keeps the record from this person: no entry, or what they hear about a record that does not exist."""
        if "is disabled" in answer[1]:
            return False  # refused to everyone, which says nothing about this person
        return answer[0] in (403, 404) or answer[0] != 500 and answer == self.answer(client, self.nobodys)

    def opens_for(self, people, refusal):
        """Whether one of those it is for gets further with the same request. If none does, the refusal proved nothing."""
        answers = []
        for person in people:
            answers.append(self.answer(person))
            if answers[-1][0] not in (401, 403, 500) and answers[-1] != refusal:
                return True
        return answers


def _requests(routes, made):
    """One request of each route about the real record, or one for each kind of PDF where the route takes them all.

    Reads come first and deletions last, the newest record before what it belongs to, so each still finds its record.
    """
    age, bodies, reads, changes, deletions = list(made), requests_that_say_enough(made), [], [], []
    for op in routes:
        kinds = kinds_named(op)
        values = {name: made[kind] for name, kind in kinds.items()}
        sources = [{"source_type": source, "source_id": made[table]} for source, table in PDF_SOURCES.items()]
        requests = [Request(op, {**values, **source}, bodies.get(op.name, {})) for source in (sources if "source_type" in op.names else [{}])]
        if op.method == "DELETE" and op.name not in FIRST:
            newest = max((age.index(kind) for kind in kinds.values()), default=len(age))
            deletions += [((-newest, -op.path.count("/")), r) for r in requests]
        elif op.name in FIRST:
            changes[:0] = requests
        else:
            (reads if op.method == "GET" else changes).extend(requests)
    return [*reads, *changes, *(r for _, r in sorted(deletions, key=lambda d: d[0]))]


def _contents():
    """A fingerprint of every table of the current city."""
    from app.db import pool

    with pool.connection() as conn:
        tables = [r["tablename"] for r in conn.execute("SELECT tablename FROM pg_tables WHERE schemaname = current_schema()").fetchall()]
        parts = [names.SQL("SELECT {} AS name, md5(coalesce(string_agg(t::text, '' ORDER BY t::text), '')) AS rows FROM {} t").format(t, names.Identifier(t))
                 for t in tables]
        return {r["name"]: r["rows"] for r in conn.execute(names.SQL(" UNION ALL ").join(parts)).fetchall()}


def _listed(found):
    return "\n" + "\n".join(f"{name}: {str(what)[:300]}" for name, what in found.items())


def _changed(before):
    return [table for table, rows in _contents().items() if rows != before[table]]


class City:
    def __init__(self, slug, schema, first_number):
        self.slug, self.schema = slug, schema
        with self.current():
            open_everything()
            start_numbers_at(first_number)
            self.owner, self.member, self.admin = self.person(), self.person("council_member"), self.person("admin")
            self.made = one_of_each(self.owner.user, self.member.user)

    @contextmanager
    def current(self):
        from app import tenancy

        with tenancy.tenant_context(self.slug, self.schema):
            yield

    def person(self, role="applicant", *permissions):
        return sign_up(role, *permissions, client=browser(**{"X-Tenant-Slug": self.slug}))


@pytest.fixture()
def cities(api_client, monkeypatch, outside_calls_blocked):  # noqa: F811
    with another_city(monkeypatch) as (slug, schema):
        yield City("default", "public", 50_000), City(slug, schema, 5_000_000)


@pytest.fixture(autouse=True)
def _all_features_open(monkeypatch):
    monkeypatch.setattr("app.registry.feature_gate.is_feature_enabled", lambda *_args, **_kwargs: True)
    monkeypatch.setenv("ENABLE_EXPERIMENTAL_FEATURES", "true")


@pytest.mark.parametrize("asking", ["first", "second"])
def test_a_city_reaches_no_record_of_another(cities, routes, asking):
    # A city on a shared server is refused what its provider manages, whatever the number.
    routes = [op for op in routes if "+self-hosted" not in MARKS[op.name]]
    here, there = cities if asking == "first" else cities[::-1]
    with there.current():
        publish()
        before, files = _contents(), stored()
    refusals = _refused_by_all((request, here.admin) for request in _requests(routes, there.made))
    with there.current():
        assert _changed(before) == []
        assert stored() >= files
    _open_for(refusals, (there.admin, there.owner, there.member))


def _refused_by_all(asked):
    """Asks each, and gives the last refusal of each request."""
    refusals, let_in = {}, {}
    for request, person in asked:
        refusals[request] = answer = request.answer(person)
        if not request.refused(person, answer):
            let_in[f"{person.user['username']} {request.name}"] = answer
    assert not let_in, _listed(let_in)
    return refusals


def _open_for(refusals, people):
    unproven = {request.name: (refusal, further) for request, refusal in refusals.items() if (further := request.opens_for(people, refusal)) is not True}
    assert not unproven, _listed(unproven)


def _clerk_permissions(op):
    """Every permission but those that make these records someone's work: the ones that open other routes of the same area."""
    area = "/".join(op.template.split("/")[:3]) + "/"
    needed = {p for name, section in WHO.items() if name.split()[1].startswith(area) and ": " in section
              for part in section.split(": ")[1].split(", ") for p in part.split(" or ")}
    modules = {p.split(".")[0] for p in needed}
    # Those who may only send in their own things keep that: it must not open the things of others.
    return frozenset(p for p in _all_permissions() if p.split(".")[0] not in modules or p.endswith((".submit", ".log")))


def test_a_person_reaches_no_record_of_another(api_client, routes, outside_calls_blocked):  # noqa: F811
    routes = [op for op in routes if not KNOWN_BY_NUMBER & set(op.names)]
    city = City("default", "public", 50_000)
    neighbor, colleague = city.person(), city.person("council_member")
    clerks = {permissions: city.person("read_only", *permissions) for permissions in {_clerk_permissions(op) for op in routes}}
    # An item or a facility that is offered is for everyone; publish() offers them.
    sql("UPDATE permit_uses SET is_active = FALSE")
    sql("UPDATE reservable_facilities SET is_active = FALSE")
    before, files = _contents(), stored()
    refusals = _refused_by_all(
        (request, person) for request in _requests(routes, city.made)
        for person in (clerks[_clerk_permissions(request.op)], colleague, neighbor))
    assert _changed(before) == []
    assert stored() >= files
    publish()
    _open_for(refusals, (city.admin, city.owner, city.member))


class IdInRequest:
    """A route's request whose body or query names a record, with everything else in it from `made`."""

    def __init__(self, op, field, made):
        self.op, self.field, self.made, self.name = op, field, made, f"{op.name} {field}"
        self.at = op.at({**{name: made[kind] for name, kind in kinds_named(op).items()}, **ANY_SOURCE}) if op.names else op
        self.kinds = ids_in(op)

    def answer(self, client, number):
        """What this person hears when the field has this number, without the numbers that differ from one request to the next."""
        try:
            res = self.at.send(client, **with_ids(self.op, self.made, {self.field: number}))
        except Exception as exc:  # the test client passes on what a visitor would see as a server error
            return 500, repr(exc)
        return res.status_code, NUMBERS.sub("#", res.text.replace(str(number), "#"))

    def nobodys(self, client):
        return self.answer(client, MISSING_ID if isinstance(self.made[self.kinds[self.field]], int) else "nobody")


@pytest.fixture()
def ids_named(api_app, monkeypatch):
    """Every route with an id in its body or query, and that field. Those of the public come last, when the records are public."""
    monkeypatch.setenv("APP_BASE_URL", "https://city.example.com")
    monkeypatch.setenv("TENANT_BASE_DOMAIN", "example.com")
    ops = operations(api_app, "GET", "POST", "PUT", "PATCH", "DELETE")
    return [(op, field) for op in sorted(ops, key=lambda op: (op.name in THEN, _needs_public(op))) for field in reversed(ids_in(op))]


def _for_all(op):
    return WHO.get(op.name) in ("everyone", "signed in")


def _needs_public(op):
    """Whether the route takes only public records: those of the public, and staff who sell a spot."""
    return _for_all(op) or op.name == "POST /api/calendar/spots/orders"


def test_an_id_in_a_request_reaches_no_record_of_another_city(cities, ids_named):
    there, here = cities  # a table of the first city is what a query finds that names no city
    with there.current():
        publish()
        before = _contents()
    wrong = {}
    for op, field in ids_named:
        if _needs_public(op):
            with here.current():
                publish()
        request = IdInRequest(op, field, here.made)
        nobodys = request.nobodys(here.admin)
        theirs, ours = (request.answer(here.admin, city.made[request.kinds[field]]) for city in (there, here))
        if theirs != nobodys or 500 in (nobodys[0], ours[0]) or (ours == nobodys) != (request.name in SAME_ANSWER):
            wrong[request.name] = [str(answer)[:90] for answer in (theirs, nobodys, ours)]
    with there.current():
        assert _changed(before) == []
    assert not wrong, "The answers for the other city's record, for nobody's and for our own:" + _listed(wrong)


def test_an_id_in_a_request_reaches_no_record_of_another_person(api_client, ids_named, outside_calls_blocked):  # noqa: F811
    city = City("default", "public", 50_000)
    neighbor, colleague = city.person(), city.person("council_member")
    own_permit = add("permits", permit_number="P-OWN", applicant_user_id=neighbor.user["id"], applicant_username=neighbor.user["username"],
                     permit_type_id=city.made["permit_types"], permit_use_id=city.made["permit_uses"], status="draft")
    own_proposal = add("council_submissions", submitted_by=colleague.user["id"], submitted_username=colleague.user["username"])
    before, asked, let_in, unproven = _contents(), [], {}, {}
    for op, field in ids_named:
        if (_for_all(op) or ".submit" in WHO[op.name]) and ids_in(op)[field] not in ANYONE_MAY_NAME and f"{op.name} {field}" not in SAME_ANSWER:
            asked.append(IdInRequest(op, field, city.made))
            request = IdInRequest(op, field, {**city.made, "permits": own_permit, "council_submissions": own_proposal})
            for person in (neighbor, colleague):
                answer = request.answer(person, city.made[request.kinds[field]])
                if answer[0] not in (401, 403, 404) and (answer[0] == 500 or answer != request.nobodys(person)):
                    let_in[f"{person.user['username']} {request.name}"] = answer
    assert not let_in, _listed(let_in)
    assert _changed(before) == []
    publish()
    for request in asked:
        answer, nobodys = request.answer(city.admin, city.made[request.kinds[request.field]]), request.nobodys(city.admin)
        if answer == nobodys or answer[0] == 500:
            unproven[request.name] = (answer, nobodys)
    assert asked and not unproven, _listed(unproven)


def test_nobody_writes_on_another_persons_complaint(api_app, admin_client):
    mine, neighbor, colleague = sign_up(), sign_up(), sign_up("council_member")
    case = file_complaint(mine)
    for other in (neighbor, colleague):
        assert say(other, case, "I live next door").status_code == 403
        assert attach(other, case).status_code in (403, 404)
    assert sql("SELECT count(*) FROM complaint_messages WHERE complaint_id = %s", case["id"])[0] == 0
    assert sql("SELECT count(*) FROM complaint_documents WHERE complaint_id = %s", case["id"])[0] == 0
    ok(say(mine, case, "It is still there"), 201)


def test_a_council_member_changes_only_their_own_proposal(api_app):
    mine, colleague = sign_up("council_member"), sign_up("council_member")
    proposal = ok(mine.post("/api/agendas/council/submissions", json={"title": "Crosswalk"}), 201)["id"]
    url = f"/api/agendas/council/submissions/{proposal}"
    paper = {"files": {"file": ("map.txt", b"Map")}}
    held = ok(mine.post(f"{url}/documents", **paper), 201)["id"]
    assert colleague.patch(url, json={"title": "Bench"}).status_code == 403
    assert colleague.post(f"{url}/documents", **paper).status_code == 403
    assert agree(colleague, "DELETE", f"{url}/documents/{held}").status_code == 403
    assert agree(colleague, "DELETE", url).status_code == 403
    assert proposal not in [p["id"] for p in ok(colleague.get("/api/agendas/council/submissions"))]
    assert sql("SELECT title, (SELECT count(*) FROM council_submission_documents WHERE submission_id = s.id) "
               "FROM council_submissions s WHERE id = %s", proposal) == ("Crosswalk", 1)
    ok(mine.patch(url, json={"title": "Two crosswalks"}))
