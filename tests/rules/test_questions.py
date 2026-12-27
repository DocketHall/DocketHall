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

from tests.support.paths import REPO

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
    assert found - {"core/toast.tsx", "core/ReauthDialog.tsx"} == _READS_WORDING, "Have the server ask with ask_first() instead."


# The other screens ask before a delete themselves. In these modules the server does, so the assistant asks the same.
_SERVER_ASKS_BEFORE_DELETES = ("agendas", "calendar", "communications", "complaints", "records")


def test_a_screen_does_not_repeat_the_question_the_server_asks_before_a_delete():
    found = {
        str(p.relative_to(WEB)) for module in _SERVER_ASKS_BEFORE_DELETES for p in (WEB / "modules" / module).rglob("*.ts*")
        if "__tests__" not in p.parts and "method: 'DELETE'" in (text := p.read_text(encoding="utf-8")) and "confirmAction(" in text
    }
    assert not found, "ask_to_delete() on the server asks. Remove confirmAction() here."


# Questions about something other than money: typed text that would be lost.
_ASKS_IN_THE_BROWSER = {"core/billing/useCreateBill.ts"}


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
