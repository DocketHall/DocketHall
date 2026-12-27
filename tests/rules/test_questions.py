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

"""One way to ask the person something before going on: `app/ask_first.py`, shown by `web/src/core/http.ts`."""

import re

import pytest
from fastapi.routing import iter_route_contexts

from tests.support.call_graph import reaches
from tests.support.paths import REPO
from tests.support.screen_questions import matches, questions_of, requests_after_a_question

APP = REPO / "api" / "app"
WEB = REPO / "web" / "src"

# A flag a screen sends to get past a refusal means that the screen has to know the rule.
_FLAG = re.compile(
    r"^\s+(confirm(?:ed)?(?:_(?!token|days)\w+)?|override_\w+|force(?:_\w+)?|allow_overpayment|acknowledge\w*)"
    r"\s*:[^=\n]*=\s*(?:Form\(|Query\(|Field\(|False|0)", re.M)


def _python():
    return ((str(p.relative_to(APP)), p.read_text(encoding="utf-8")) for p in APP.rglob("*.py"))


def test_requests_have_no_flag_to_get_past_a_refusal():
    found = {
        (name, flag) for name, text in _python() if name.endswith(("models.py", "routes.py", "storage_admin.py", "remediate.py", "accounts.py"))
        for flag in _FLAG.findall(text)
    }
    assert not found, "Use ask_first() instead of a flag"


# Shorten this list, never add to it.
_READS_WORDING = {"modules/communications/notices/manage/constants.ts"}


def test_screens_do_not_read_the_words_of_a_refusal_to_decide_what_to_ask():
    pattern = re.compile(r"/[^/\n]+/i?\.test\((?:err\w*\??\.)?message|[A-Z_]+\.test\(err\w*\??\.message")
    found = {
        str(p.relative_to(WEB)) for p in WEB.rglob("*.ts*")
        if "__tests__" not in p.parts and pattern.search(p.read_text(encoding="utf-8"))
    }
    assert found - {"core/toast.tsx"} == _READS_WORDING, "Have the server ask with ask_first() instead."


# The other screens ask before a delete themselves. In these modules the server does, so the assistant asks the same.
_SERVER_ASKS_BEFORE_DELETES = ("agendas", "calendar", "communications", "complaints", "records")


def test_a_screen_does_not_repeat_the_question_the_server_asks_before_a_delete():
    found = {
        str(p.relative_to(WEB)) for module in _SERVER_ASKS_BEFORE_DELETES for p in (WEB / "modules" / module).rglob("*.ts*")
        if "__tests__" not in p.parts and "method: 'DELETE'" in (text := p.read_text(encoding="utf-8")) and "confirmAction(" in text
    }
    assert not found, "ask_to_delete() on the server asks. Remove confirmAction() here."


# Questions about something other than money: typed text that would be lost, and spots that a buyer gives up.
_ASKS_IN_THE_BROWSER = {"core/billing/useCreateBill.ts", "modules/spots/useSpotOrderActions.ts"}


def test_the_server_asks_every_question_about_money():
    """A question worded by a screen repeats the server's amounts, and nobody who uses the server otherwise sees it."""
    places = (
        "core/bill", "core/Bill", "core/Payment", "core/Unapplied", "admin/lateFees/", "modules/citations/", "modules/utilities/",
        "modules/spots/", "modules/permits/tabs/Fee", "modules/permits/RenewalsPage",
    )
    found = {
        name for p in WEB.rglob("*.ts*")
        if (name := str(p.relative_to(WEB))).startswith(places) and "__tests__" not in p.parts
        and re.search(r"\b(?:confirmAction|askConfirm)\(", p.read_text(encoding="utf-8"))
    }
    assert found == _ASKS_IN_THE_BROWSER, "Have the server ask with ask_first() instead."


# Files that encrypt something, but not a setting that a person replaces.
_NOT_A_SAVED_SECRET = {
    "crypto.py": "does the encrypting",
    "migrations.py": "encrypts what an old release kept as plain text",
    "outbox.py": "encrypts the messages that wait to be sent",
    "sign_in/two_factor_routes.py": "refuses a new two-factor code while one is on",
}


def test_what_saves_a_secret_asks_before_the_old_one_is_lost():
    found = {
        name for name, text in _python()
        if re.search(r"\bencrypt_(?:secret|config_secrets)\(", text) and "ask_to_replace_secrets(" not in text
    }
    assert found == _NOT_A_SAVED_SECRET.keys(), "Call saved_secrets.ask_to_replace_secrets() before you save it."


# About the file that was chosen, or what somebody else saved meanwhile. No screen can know that beforehand.
_NEWS_TO_THE_SCREEN = frozenset({"pdf_accessibility/companions.py:_go_past_the_checks", "two_editors.py:ask_about"})


def _routes_that_ask() -> list[tuple[str, str]]:
    """The method and the full path of each route that can ask."""
    from app.main import app

    found = []
    for route in iter_route_contexts(app.routes):
        if (function := getattr(route, "endpoint", None)) and function.__module__.startswith("app."):
            name = f"{function.__module__.removeprefix('app.').replace('.', '/')}.py:{function.__name__}"
            path = name if (APP / name.split(":")[0]).is_file() else name.replace(".py:", "/__init__.py:")
            if reaches(path, "ask_first.py:ask_first", leaving_out=_NEWS_TO_THE_SCREEN):
                found += [(method, route.path) for method in route.methods or ()]
    return found


# A screen that asks about something else than the server does, before the same request. Each with what it asks about.
_ASKS_ABOUT_SOMETHING_ELSE = {
    "modules/agendas/live/useClerkActions.ts asks before PATCH /api/agendas/*":
        "warns that another day's meeting is open; the server asks about changes to a final agenda",
}


def _asked_twice(screens: dict[str, str], asking: list[tuple[str, str]]) -> list[str]:
    """Where a screen asks and then sends a request about which the server asks as well."""
    shared = frozenset({"confirmAction"}).union(*(questions_of(text)[1] for text in screens.values()))
    return sorted({
        f"{name} asks before {method} {address}"
        for name, text in screens.items()
        for _, _, requests in requests_after_a_question(text, shared | questions_of(text)[0])
        for method, address in requests
        if any(method == verb and matches(address, route) for verb, route in asking)
    })


def test_a_screen_does_not_ask_before_a_request_that_the_server_asks_about():
    screens = {
        str(p.relative_to(WEB)): p.read_text(encoding="utf-8") for p in WEB.rglob("*.ts*")
        if "__tests__" not in p.parts and p.name != "ConfirmDialog.tsx"
    }
    asking = _routes_that_ask()
    assert ("POST", "/api/codification/sections/bulk-action") in asking and ("POST", "/api/backup/import") in asking
    assert _asked_twice(screens, asking) == sorted(_ASKS_ABOUT_SOMETHING_ELSE), (
        "Is the person asked the same twice? Then delete the question on the screen: the server words it. "
        "If the screen asks about something else, name it in the list with what that is.")


_ASKS = "if (!(await confirmAction({ title: `Delete ${x}?`, danger: true }))) return;"


@pytest.mark.parametrize("screen", [
    f"const go = async () => {{ {_ASKS} try {{ await api(`/api/things/${{thing.id}}`, {{ method: 'DELETE' }}); }} finally {{ done(); }} }};",
    f"function go({{ thing }}: Props): Promise<void> {{ if (thing) {{ {_ASKS} }} return api<Thing>(`/api/things/${{thing.id}}?x=1`, {{ method: 'DELETE' }}); }}",
    f"const BASE = '/api/things'; const go = async () => {{ {_ASKS} const url = `${{BASE}}/${{id}}`; await apiFetch(url, {{ method: 'DELETE' }}); }};",
    f"const send = async () => {{ await api(`/api/things/${{id}}`, {{ method: 'DELETE' }}); }};\nconst go = async () => {{ {_ASKS} await send(); }};",
    "export function sure(x: string) { return confirmAction({ title: x }); }\n"
    "const go = async () => { if (!(await sure('a'))) return; await api(`/api/things/${id}`, { method: 'DELETE' }); };",
])
def test_the_check_finds_a_question_that_is_asked_twice(screen):
    assert len(_asked_twice({"a.ts": screen}, [("DELETE", "/api/things/{thing_id}")])) == 1
    for other in (("PATCH", "/api/things/{thing_id}"), ("DELETE", "/api/things"), ("DELETE", "/api/things/{thing_id}/files")):
        assert _asked_twice({"a.ts": screen}, [other]) == []


@pytest.mark.parametrize("screen", [
    f"const other = async () => {{ {_ASKS} setX(''); }};\nconst go = async () => {{ await api(`/api/things/${{id}}`, {{ method: 'DELETE' }}); }};",
    f"const go = async () => {{ await api(`/api/things/${{id}}`, {{ method: 'DELETE' }}); {_ASKS} setX(''); }};",
    "const go = async () => { await api(`/api/things/${id}`, { method: 'DELETE' }); };",
])
def test_the_check_leaves_alone_a_question_about_something_else(screen):
    assert _asked_twice({"a.ts": screen}, [("DELETE", "/api/things/{thing_id}")]) == []
