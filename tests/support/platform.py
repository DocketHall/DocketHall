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

import copy
import io
import ipaddress
import re
import socket
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from urllib.parse import quote

import pytest

from tests.support.days import some_day_ahead
from tests.support.payments import ok, sql
from tests.support.waiting import wait_until

MISSING_ID = 99999999
PASSWORD = "Correct-Horse-Battery-9"


def blank_pdf() -> bytes:
    from pypdf import PdfWriter

    out, page = io.BytesIO(), PdfWriter()
    page.add_blank_page(width=612, height=792)
    page.write(out)
    return out.getvalue()


PDF = blank_pdf()


class Operation:
    """One method and path, and the smallest request its schema accepts."""

    def __init__(self, schema, path, method, spec):
        self._schemas = schema.get("components", {}).get("schemas", {})
        self.path, self.method, self.spec = path, method, spec
        self.name, self.template = f"{method} {path}", path
        self.names = re.findall(r"\{(\w+)", path)
        self.parameters = spec.get("parameters", [])
        content = (spec.get("requestBody") or {}).get("content", {})
        self._json = content.get("application/json", {}).get("schema")
        self.is_json = bool(self._json)
        self._form = self._resolve((content.get("multipart/form-data") or content.get("application/x-www-form-urlencoded") or {}).get("schema") or {})
        self.file_fields = [n for n, s in self._form.get("properties", {}).items() if self._is_file(s)]

    def _resolve(self, schema):
        while "$ref" in schema:
            schema = self._schemas[schema["$ref"].rsplit("/", 1)[1]]
        return schema

    def _is_file(self, schema):
        schema = self._resolve(schema)
        if "anyOf" in schema:
            return any(self._is_file(s) for s in schema["anyOf"])
        if schema.get("type") == "array":
            return self._is_file(schema["items"])
        return schema.get("format") == "binary" or schema.get("contentMediaType") == "application/octet-stream"

    def _sample(self, schema, name=""):
        schema = self._resolve(schema)
        if "const" in schema:
            return schema["const"]
        if "enum" in schema:
            return schema["enum"][0]
        for key in ("anyOf", "allOf", "oneOf"):
            if key in schema:
                return self._sample(schema[key][0], name)
        kind = schema.get("type")
        if kind == "object":
            return {n: self._sample(schema["properties"][n], n) for n in schema.get("required", [])}
        if kind == "array":
            return [self._sample(schema["items"], name)] * max(1, schema.get("minItems", 0))
        if kind == "integer":
            return max(1, schema.get("minimum", 1))
        if kind == "number":
            return max(1, schema.get("minimum", 1))
        if kind == "boolean":
            return True
        text = _text_for(name)
        return text.ljust(schema.get("minLength", 0), "x")[: schema.get("maxLength", 10_000)]

    def url(self):
        kinds = {p["name"]: p["schema"].get("type") for p in self.parameters if p["in"] == "path"}
        return re.sub(r"\{(\w+)(?::\w+)?\}", lambda m: "nobody" if kinds.get(m[1]) == "string" else str(MISSING_ID), self.path)

    def at(self, values):
        """The same request about these records: a value for each name in braces."""
        op = copy.copy(self)
        op.path = re.sub(r"\{(\w+)(?::\w+)?\}", lambda m: quote(str(values[m[1]]), safe=""), self.template)
        return op

    def query(self):
        return {p["name"]: self._sample(p["schema"], p["name"]) for p in self.parameters if p["in"] == "query" and p.get("required")}

    def body(self):
        if self._json:
            return {"json": self._sample(self._json)}
        if not self._form:
            return {}
        files = {n: ("file.pdf", PDF, "application/pdf") for n in self.file_fields}
        data = {n: self._sample(s, n) for n, s in self._form["properties"].items() if n in self._form.get("required", []) and n not in files}
        return {"files": files or None, "data": data}

    def full_body(self):
        """The JSON body with its optional fields too."""
        fields = self._resolve(self._json).get("properties")
        if not fields:
            return self._sample(self._json)
        return {n: v for n, s in fields.items() if (v := self._sample(s, n)) is not None}

    def send(self, client, **over):
        """Send it. The client stays signed in as it was, even if the answer signs it out."""
        signed_in = list(client.cookies.jar)
        try:
            return client.request(self.method, self.url(), follow_redirects=False, **{"params": self.query(), **self.body(), **over})
        finally:
            client.cookies.clear()
            for cookie in signed_in:
                client.cookies.jar.set_cookie(cookie)

    def fields(self):
        """Every value the body takes: (path to it, its schema). List items are written as "[]"."""
        return [*self._walk(self._json or {}, ()), *self._walk(self._form, ())]

    def takes_text(self, schema):
        return any(s["type"] == "string" and not {"enum", "const"} & set(s) for _, s in self._walk(schema, ()))

    def _walk(self, schema, path):
        schema = self._resolve(schema)
        for part in (*schema.get("anyOf", ()), *schema.get("allOf", ()), *schema.get("oneOf", ())):
            yield from self._walk(part, path)
        kind = schema.get("type")
        if kind == "object":
            for name, part in schema.get("properties", {}).items():
                yield from self._walk(part, (*path, name))
        elif kind == "array":
            yield from self._walk(schema.get("items", {}), (*path, "[]"))
        elif kind:
            yield path, schema


def _text_for(name):
    if "email" in name:
        return "pat@example.com"
    if name.endswith(("date", "_on", "_at")):
        return some_day_ahead()
    if "url" in name or "website" in name:
        return "https://example.com/"
    return "1"


def operations(app, *methods):
    """Every operation the running app offers, so a new route is included without being listed anywhere."""
    schema = app.openapi()
    return [
        Operation(schema, path, method.upper(), spec)
        for path, item in schema["paths"].items()
        for method, spec in item.items()
        if method.upper() in methods
    ]


def picture(size=(8, 8)) -> bytes:
    from PIL import Image

    out = io.BytesIO()
    Image.new("RGB", size).save(out, format="PNG")
    return out.getvalue()


def stored() -> set[str]:
    from app.storage import document_bucket, document_storage

    return {o.object_name for o in document_storage().list_objects(document_bucket(), recursive=True)}


def store(key, data: bytes) -> None:
    from app.storage import document_bucket, document_storage

    document_storage().put_object(document_bucket(), key, io.BytesIO(data), length=len(data))


def unstore(key) -> None:
    from app.storage import document_bucket, document_storage

    document_storage().remove_object(document_bucket(), key)


def browser(**headers):
    from app.main import app
    from fastapi.testclient import TestClient

    return TestClient(app, headers={"X-Requested-With": "test", **headers})


def sign_up(role="applicant", *permissions, client=None, **fields):
    """A signed-in user with this role and these extra permissions. `client.user` has the id, name and email."""
    import json

    from app.auth.passwords import hash_password

    name = f"user_{uuid.uuid4().hex[:8]}"
    user = {"username": name, "email": f"{name}@example.com", "role": role, "permissions": json.dumps(permissions),
            "password_hash": hash_password(PASSWORD), "email_verified": True, **fields}
    number = sql(f"INSERT INTO users ({', '.join(user)}) VALUES ({', '.join(['%s'] * len(user))}) RETURNING id", *user.values())[0]
    client = client or browser()
    ok(client.post("/api/login", json={"username": name, "password": PASSWORD}))
    client.user = {"id": number, "username": name, "email": user["email"]}
    return client


@contextmanager
def another_city(monkeypatch, slug="oakridge"):
    """A second city on the same server. Gives its (slug, schema); its requests carry X-Tenant-Slug."""
    monkeypatch.setenv("MULTI_TENANT", "true")
    monkeypatch.setenv("ALLOW_TENANT_HEADER", "true")
    monkeypatch.setenv("PLATFORM_ADMIN_TOKEN", "token")
    made = ok(browser().post("/api/platform/tenants", headers={"X-Platform-Token": "token"},
                             json={"slug": slug, "display_name": "Oakridge"}), 201)
    yield made["slug"], made["schema_name"]


def fail_writes_to(table) -> None:
    """From now until the end of the test the database refuses to add, change or delete rows of this table."""
    sql("CREATE SCHEMA broken")
    sql("CREATE FUNCTION broken.fail() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE 'disk full'; END $$")
    sql(f"CREATE TRIGGER broken AFTER INSERT OR UPDATE OR DELETE ON {table} FOR EACH ROW EXECUTE FUNCTION broken.fail()")


def while_changing(change, params, *calls):
    """Run `calls` while another transaction holds an unfinished `change`, then let that finish.

    Each call has reached the held row (or ended) before the change is committed, so the order is
    the same every time. Returns what the calls returned.
    """
    import psycopg
    from app.db import conninfo

    waiting = (
        "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() AND wait_event_type = 'Lock'"
    )
    with ThreadPoolExecutor(len(calls)) as threads, psycopg.connect(conninfo(), autocommit=True) as watcher:
        with psycopg.connect(conninfo()) as other:
            other.execute(change, params)
            results = [threads.submit(call) for call in calls]
            wait_until(lambda: watcher.execute(waiting).fetchone()[0] >= sum(not r.done() for r in results),
                       "the calls never reached the held row")
        return [r.result(timeout=30) for r in results]


@pytest.fixture()
def outside_calls_blocked(monkeypatch):
    """Stops every call to an outside service, and gives the list of hosts the app tried to reach."""
    connect, look_up, tried = socket.socket.connect, socket.getaddrinfo, []

    def check(host):
        try:
            outside = ipaddress.ip_address(host or "127.0.0.1").is_global
        except ValueError:
            outside = "." in str(host)
        if outside:
            tried.append(host)
            raise socket.gaierror("Tests may not reach outside services")

    def nearby_connect(self, address):
        if isinstance(address, tuple):
            check(address[0])
        return connect(self, address)

    def nearby_look_up(host, *args, **kwargs):
        check(host.decode() if isinstance(host, bytes) else host)
        return look_up(host, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", nearby_connect)
    monkeypatch.setattr(socket, "getaddrinfo", nearby_look_up)
    return tried


@pytest.fixture(autouse=True)
def nothing_leaves_this_computer(outside_calls_blocked):
    """Import both in a file whose requests could make the app call an outside service: the test fails if one does."""
    yield
    assert outside_calls_blocked == []
