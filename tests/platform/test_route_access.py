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

"""Who may use each route. `route_access.txt` states it, and every route is asked by each kind of user."""

import base64
import itertools
from pathlib import Path

import pytest

from tests.support.accounts import make_user, token_browser
from tests.support.integrations import staff
from tests.support.payments import sql
from tests.support.platform import operations
from tests.support.platform import outside_calls_blocked  # noqa: F401

TABLE = Path(__file__).with_name("route_access.txt")
HELP = f"State who may use it in {TABLE.name}"
# Refusals that are about what was sent or which features are on, not about who is asking.
OTHER_REASONS = ("Invalid password", "Invalid username", "Public AI Assistant", "Print & Mail", "Invalid or expired confirmation")
FILLS_THE_SITE = "POST /api/backup/seed-demo"  # asked only by those it refuses; its own tests run it
TOKEN_MARKS = {"+token", "+no-token"}
HOW_TO_CHOOSE = f"""Say what a personal access token may do there, in {TABLE.name}:
  +no-token  if no permission says that somebody may do it. The route then takes require_session_authenticated.
  +token     if a permission covers it. The route then asks in_person() before it gives anything because of who somebody is."""
BEARER_ONLY = {"POST /api/mcp"}  # accepts only Bearer PATs, not session cookies; tested in test_mcp_server.py


def _depends_on_the_person(section):
    """Whether its routes are open because of who somebody is, or hold what people sent in themselves."""
    return section in ("signed in", "staff") or ".submit" in section


def _read_table():
    """The section and the marks of each route. What a section says about tokens counts for its routes that say nothing."""
    who, marks, section, for_all = {}, {}, None, set()
    for line in TABLE.read_text(encoding="utf-8").splitlines():
        if line.startswith("["):
            section, _, rest = line[1:].partition("]")
            for_all = set(rest.split())
            assert not (for_all and _depends_on_the_person(section)), f"Each route of [{section}] says itself what a token may do"
        elif line and not line.startswith("#"):
            method, path, *extra = line.split()
            assert f"{method} {path}" not in who, f"{method} {path} is listed twice"
            who[f"{method} {path}"], marks[f"{method} {path}"] = section, set(extra) if TOKEN_MARKS & set(extra) else {*extra, *for_all}
    return who, marks


WHO, MARKS = _read_table()
SECTIONS = list(dict.fromkeys(WHO.values()))
BY_PERMISSION = [s for s in SECTIONS if s.startswith(("any of: ", "all of: "))]


def _permissions(section):
    """What is needed, each as the permissions that serve equally."""
    return [set(part.split(" or ")) for part in section.split(": ", 1)[1].split(", ")]


def _all_permissions():
    from app.auth.roles import ROLE_PRESET_PERMISSIONS
    from app.registry import all_permissions_catalog

    given = {p for preset in ROLE_PRESET_PERMISSIONS.values() for p in preset} - {"*"}
    return given | {p["key"] for p in all_permissions_catalog()}


def _refused(res):
    if res.status_code not in (401, 403):
        return False
    return not str(res.json().get("detail")).startswith(OTHER_REASONS)


@pytest.fixture()
def admitted(api_app, outside_calls_blocked, monkeypatch):  # noqa: F811
    monkeypatch.setattr("app.registry.feature_gate.is_feature_enabled", lambda *_args, **_kwargs: True)
    routes = [op for op in operations(api_app, "GET", "POST", "PUT", "PATCH", "DELETE") if op.path != "/api/logout" and op.name != FILLS_THE_SITE]

    def ask(client, *sections):
        """The routes, of these sections or of all, that let this client in."""
        asked = [op for op in routes if not sections or WHO.get(op.name) in sections]
        return {op.name for op in asked if not _refused(op.send(client))}

    return ask


def _listed(*sections):
    return {name for name, section in WHO.items() if section in sections and name != FILLS_THE_SITE}


def test_every_route_states_who_may_use_it(api_app):
    routes = {op.name for op in operations(api_app, "GET", "POST", "PUT", "PATCH", "DELETE")} - {"POST /api/logout"} - BEARER_ONLY
    assert routes - set(WHO) == set(), HELP
    assert set(WHO) - routes == set(), "listed, but gone"


def test_every_route_says_what_a_token_may_do():
    undecided = "".join(f"\n  {name}" for name, marks in MARKS.items() if len(marks & TOKEN_MARKS) != 1)
    assert not undecided, f"{HOW_TO_CHOOSE}\nNot said:{undecided}"


def test_every_permission_opens_something(api_app):
    # assistant.use opens the assistant only to a council member; see test_the_assistant_is_for_staff.
    # complaints.view_private only shows more of what complaints.manage opens; mcp.use is Bearer-only.
    assert _all_permissions() - {p for s in BY_PERMISSION for some in _permissions(s) for p in some} == {"assistant.use", "complaints.log", "complaints.view_private", "mcp.use"}


def test_a_visitor_can_use_only_what_is_for_everyone(admitted, anon_client):
    assert admitted(anon_client) == _listed("everyone")


def test_an_account_without_permissions_adds_only_what_is_for_the_signed_in(admitted):
    assert admitted(staff(role="read_only")) == _listed("everyone", "signed in")


def test_the_assistant_is_for_staff(admitted, applicant_client):
    assert admitted(applicant_client, "staff") == set()
    # A council member has what a resident has, whatever else they may do. An employee needs a permission for their job.
    for nobody in (staff(role="council_member"), staff("agendas.manage", role="council_member"), staff()):
        assert admitted(nobody, "staff") == set()
    for somebody in (staff("utilities.manage"), staff("agendas.submit"), staff(role="admin_staff")):
        assert admitted(somebody, "staff") == _listed("staff")
    assistant = {name for name in _listed("staff") if "/api/ai/" in name}
    assert assistant and admitted(staff("assistant.use", role="council_member"), "staff") == assistant


@pytest.mark.parametrize("section", BY_PERMISSION)
def test_a_route_needs_its_permission(admitted, section):
    needed = _permissions(section)
    # Every other permission together does not help, so none of them does alone.
    others = _all_permissions() - set().union(*needed)
    if section.startswith("any of"):
        assert admitted(staff(*others, role="read_only"), section) == set()
        combinations = [{permission} for some in needed for permission in some]
    else:
        for part in needed:
            assert admitted(staff(*_all_permissions() - part, role="read_only"), section) == set(), part
        combinations = [set(chosen) for chosen in itertools.product(*needed)]
    for permissions in combinations:
        assert admitted(staff(*permissions, role="read_only"), section) == _listed(section), permissions


def test_sample_data_needs_an_administrator(api_app, anon_client):
    fill, = [op for op in operations(api_app, "POST") if op.name == FILLS_THE_SITE]
    assert WHO[FILLS_THE_SITE] == "administrators"
    for client in (anon_client, staff(*_all_permissions(), role="admin_staff")):
        assert _refused(fill.send(client))


def test_every_permission_together_does_not_make_an_administrator(admitted):
    for role in ("read_only", "admin_staff"):
        assert admitted(staff(*_all_permissions(), role=role), "administrators") == set()


def _open_to_tokens(*sections):
    return {name for name in _listed(*sections) if "+token" in MARKS[name]}


@pytest.mark.parametrize("holds", ["everything", "nothing"])
def test_a_token_uses_only_what_the_table_says(admitted, monkeypatch, holds):
    """The tokens are an administrator's, so that only the permissions of the token can keep them out."""
    monkeypatch.setenv("ENABLE_EXPERIMENTAL_FEATURES", "true")
    administrator = make_user("admin")
    if holds == "everything":
        token, may_use = token_browser(administrator, *_all_permissions()), _open_to_tokens(*SECTIONS)
    else:
        token, may_use = token_browser(administrator), _open_to_tokens("everyone", "signed in")
    used = admitted(token) - BEARER_ONLY
    assert used - may_use == set(), f"A token got in. {HOW_TO_CHOOSE}"
    assert may_use - used == set(), "Marked +token, but a token is refused"


def _refused_to(admitted, admin):
    return _listed(*SECTIONS) - admitted(admin)


def test_an_administrator_can_use_everything(admitted, admin_client):
    assert _refused_to(admitted, admin_client) == set()


def test_what_needs_a_recently_confirmed_password(admitted, admin_client):
    sql("UPDATE sessions SET reauthenticated_at = now() - interval '11 minutes' RETURNING 1")
    assert _refused_to(admitted, admin_client) == {name for name, extra in MARKS.items() if "+password" in extra}


def test_what_the_hosting_provider_manages(admitted, admin_client, monkeypatch):
    monkeypatch.setenv("MANAGED_HOSTING", "true")
    monkeypatch.setenv("SECRETS_ENCRYPTION_KEY", base64.urlsafe_b64encode(b"k" * 32).decode())
    assert _refused_to(admitted, admin_client) == {name for name, extra in MARKS.items() if "+self-hosted" in extra}
