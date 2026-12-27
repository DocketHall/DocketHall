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

"""What people type is checked by one rule for each kind of input, so that every screen gives the same answer."""

import ast
import re

import security_guard

from tests.support.paths import REPO

APP = REPO / "api" / "app"


def _python():
    return {str(p.relative_to(APP)): p.read_text(encoding="utf-8") for p in sorted(APP.rglob("*.py"))}


def _sources():
    return [security_guard.Source(name, text, ast.parse(text)) for name, text in _python().items()]


def _typed_fields():
    """(file, field, type) of what a request may carry: the fields of each model, and form fields sent with a file."""
    for source in _sources():
        for field, _, stmt in security_guard.model_fields(source):
            yield source.rel, field, ast.unparse(stmt.annotation).removesuffix(" | None"), stmt
        for function in security_guard.functions(source.tree):
            for arg, default in security_guard.parameters(function):
                if arg.annotation and isinstance(default, ast.Call) and ast.unparse(default.func) == "Form":
                    yield source.rel, f"{function.name}.{arg.arg}", ast.unparse(arg.annotation).removesuffix(" | None"), arg


# Where a password is hashed. The first two are for passwords people choose; the others make random ones.
_CHOSEN = {"sign_in/registration.py", "sign_in/password_routes.py"}
_RANDOM = {"auth/schema.py", "sign_in/session_routes.py", "sso.py", "users.py"}


def test_a_password_somebody_chooses_passes_the_one_rule():
    hashes = {name for name, text in _python().items() if "hash_password(" in text and name != "auth/passwords.py"}
    assert hashes == _CHOSEN | _RANDOM, "Check a chosen password with validate_password_strength, then list the file here."
    assert {name for name in hashes if "validate_password_strength(" in _python()[name]} == _CHOSEN


def test_nothing_else_measures_a_password():
    """The password of a backup archive encrypts a file, so it has a rule of its own."""
    measures = re.compile(r"len\([\w.]*password\w*(?:\.strip\(\))?\)")
    assert {name for name, text in _python().items() if measures.search(text)} == {"auth/passwords.py", "backup/offsite.py"}


_OTHER_CONTACT_FIELDS = {
    # Lists of addresses, read by integrations/email_lists.py or email_addresses.parse_and_validate_forward_emails.
    "EmailConfigTestIn.to_email", "EventRouteIn.extra_emails", "FormIn.forward_emails", "FormPatch.forward_emails", "RuleIn.escalation_email",
    # The form sends back a number saved before there was a rule, so edits.py checks it only when it was changed.
    "PermitDraftPatchIn.applicant_phone", "PermitPatchIn.applicant_phone",
}


def test_a_field_for_a_phone_number_or_an_address_has_the_type_that_checks_it():
    """A field with another name, such as "contact", is not noticed here."""
    wrong = {
        field for _, field, kind, _ in _typed_fields()
        if kind != "bool" and (
            ("phone" in field.split(".")[1] and kind not in ("Phone", "ListedPhone"))
            or ("email" in field.split(".")[1] and kind != "Email")
        )
    }
    assert wrong == _OTHER_CONTACT_FIELDS, "Use Email, Phone or ListedPhone from bounded_types.py."


def test_an_address_put_into_a_page_is_escaped_with_its_quotes():
    """An address may have an apostrophe, which would end an attribute in single quotes."""
    assert [name for name, text in _python().items() if "quote=False" in text] == []
