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

from contextlib import contextmanager

import pytest
from psycopg import sql as names

from tests.platform.test_route_access import MARKS, WHO, _all_permissions
from tests.support.complaints import attach, file_complaint, say
from tests.support.one_of_each import PDF_SOURCES, kinds_named, one_of_each, open_everything, publish, requests_that_say_enough, start_numbers_at
from tests.support.payments import ok, sql
from tests.support.platform import MISSING_ID, another_city, browser, operations, sign_up, stored
from tests.support.platform import outside_calls_blocked  # noqa: F401

# These name a setting that every city has, or a city itself, and not a record that belongs to someone.
NOT_RECORDS = {
    "GET /api/integrations/notifications/{module_id}", "PUT /api/integrations/notifications/{module_id}",
    "PATCH /api/modules/admin/{module_id}", "PATCH /api/sla/rules/{rule_key}", "PATCH /api/platform/tenants/{slug}",
}
# Whoever has one of these numbers may use it, signed in or not. Guessing them is limited: see test_lookup_limits.py.
KNOWN_BY_NUMBER = {"order_number", "reference_number", "request_number"}
# Asked before the other changes, because one of those settles what these need to be still open.
FIRST = {"DELETE /api/my-account/addresses/{address_id}/verification", "POST /api/calendar/spots/orders/{order_id}/release"}


@pytest.fixture()
def routes(api_app, monkeypatch):
    monkeypatch.setenv("APP_BASE_URL", "https://city.example.com")
    return [op for op in operations(api_app, "GET", "POST", "PUT", "PATCH", "DELETE") if op.names and op.name not in NOT_RECORDS]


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
    before, files = _contents(), stored()
    refusals = _refused_by_all(
        (request, person) for request in _requests(routes, city.made)
        for person in (clerks[_clerk_permissions(request.op)], colleague, neighbor))
    assert _changed(before) == []
    assert stored() >= files
    publish()
    _open_for(refusals, (city.admin, city.owner, city.member))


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
    assert colleague.delete(f"{url}/documents/{held}").status_code == 403
    assert colleague.delete(url).status_code == 403
    assert proposal not in [p["id"] for p in ok(colleague.get("/api/agendas/council/submissions"))]
    assert sql("SELECT title, (SELECT count(*) FROM council_submission_documents WHERE submission_id = s.id) "
               "FROM council_submissions s WHERE id = %s", proposal) == ("Crosswalk", 1)
    ok(mine.patch(url, json={"title": "Two crosswalks"}))
