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

"""A personal access token does what its permissions say, and nothing because of whose it is.

So the code that looks at who somebody is asks `in_person` first, or stands here with what makes it right for a token too.
See `tests/platform/test_tokens_are_not_their_owner.py` for what a token hears.
"""

import ast
import re
from functools import cache

import pytest

from tests.support.paths import REPO

APP = REPO / "api" / "app"
WHO = {"id", "username", "email"}
# What the signed-in person is called where they are passed on, and a column that says whose a record is.
PERSON = re.compile(r"(^|[._])(user|caller|viewer|person|admin|actor|chosen_by)$")
WHOSE = re.compile(r"user_id$|_by$|_username$|^uploaded_|payer_email$")

OWN = "a token needs the permission to send in and follow its owner's own, and that covers this one: "
ABOUT_THE_MAIL = "only decides who is emailed, and nobody is emailed about what they did themselves"
# Functions that compare the id, sign-in name or address of who is signed in without asking `in_person`, and why that is right.
COMPARES = {
    "accounts/users.py _require_possible_change": "administrators only, which no token is; it refuses them their own account",
    "accounts/users.py reset_password": "administrators only, which no token is; it refuses them their own account",
    "accounts/users.py delete_user": "administrators only, which no token is; it refuses them their own account",
    "modules/agendas/council_submissions.py update_council_submission": OWN + "agendas.submit",
    "modules/agendas/council_submissions.py delete_council_submission": OWN + "agendas.submit",
    "modules/agendas/submission_documents.py _check_attachment": OWN + "agendas.submit",
    "modules/agendas/submission_documents.py download_council_submission_document": OWN + "agendas.submit",
    "modules/agendas/submission_documents.py remove_council_submission_document": OWN + "agendas.submit",
    "modules/complaints/documents.py _check_reader": "asks follows_own_cases, which asks in_person or for complaints.submit",
    "modules/complaints/listings.py case_open_to": "asks follows_own_cases, which asks in_person or for complaints.submit",
    "modules/complaints/filing.py _filed_as": "the public form passes in_person; the other route needs complaints.submit, or staff who typed in their own name",
    "modules/complaints/messages.py _check_resident": OWN + "complaints.submit",
    "modules/complaints/messages.py post_message": ABOUT_THE_MAIL,
    "modules/complaints/violation_notices.py _official": "needs complaints.manage; it writes out the name of staff who typed their sign-in name",
    "modules/permits/access.py check_permit_access": OWN + "permits.submit, or in_person for paying",
    "modules/permits/contractors/licenses.py resolve_contractor_link": OWN + "permits.submit",
    "modules/permits/contractors/self_routes.py _own_contact_email": "only limits which address may be put on a registration",
    "modules/permits/documents/documents.py _announce_upload": ABOUT_THE_MAIL,
    "modules/permits/documents/documents.py delete_permit_document": OWN + "permits.submit",
    "modules/permits/messages.py add_permit_message": ABOUT_THE_MAIL,
    "modules/reservations/reservation_requests.py _is_own_address": "its callers pass in_person",
    "people/public_names.py _display_name": "its callers pass in_person",
    "sign_in/registration.py confirm_email_verification": "its route refuses tokens",
}
BY_PERMISSION = "only asks for a permission"
# Functions that ask who is signed in without asking `in_person`, and why that is right. A route that takes a dependency such as
# require_permission is not one of them: `route_access.txt` says what a token may do there.
ASKS = {
    "accounts/notifications.py _require_user": "what is waiting, where each kind asks for its permission or in_person",
    "accounts/notifications.py mail_status": "the same answer for everyone: whether the city sends email",
    "docs/__init__.py list_docs": "_allowed_audiences_for_user asks in_person",
    "main.py readiness": BY_PERMISSION,
    "middleware/body_guard.py _raise_limit_for_user": "only how much may be sent, which the route then still refuses",
    "modules/agendas/helpers.py get_staff_user": BY_PERMISSION,
    "modules/agendas/helpers.py get_agenda_viewer_user": BY_PERMISSION,
    "modules/agendas/helpers.py get_council_or_staff_user": BY_PERMISSION,
    "modules/agendas/own_boards.py get_agenda_worker": BY_PERMISSION,
    "modules/agendas/packets.py get_packet_attachment_file": BY_PERMISSION,
    "modules/codification/routes.py _manages_code": BY_PERMISSION,
    "modules/communications/blog/public.py get_public_blog_post": BY_PERMISSION,
    "modules/communications/blog/public.py _serve_blog_image": BY_PERMISSION,
    "modules/complaints/enforcement.py upload_complaint_document": "check_sender asks for a permission or in_person",
    "modules/complaints/enforcement.py download_complaint_document": "_check_reader asks for a permission or follows_own_cases",
    "modules/complaints/public.py get_complaint_settings": BY_PERMISSION,
    "modules/complaints/work_orders.py add_public_request": ABOUT_THE_MAIL,
    "modules/gallery/public_routes.py get_photo_image": BY_PERMISSION,
    "modules/records/requests.py submit_request": ABOUT_THE_MAIL,
    "modules/reservations/program_registration.py _identify": "asks for a permission or is_verified_owner, which asks in_person",
    "modules/reservations/program_registration.py register": ABOUT_THE_MAIL,
    "modules/reservations/reservation_requests.py _identify": "asks for a permission, and in_person for the address",
    "modules/reservations/reservation_requests.py request_reservation": ABOUT_THE_MAIL,
    "payments/bill_access.py load_verified_public_bill": "is_verified_owner asks in_person",
    "payments/bill_pdfs.py download_public_bill_pdf": "is_verified_owner asks in_person",
    "payments/bills.py public_lookup_bills": "is_verified_owner asks in_person",
    "payments/stripe_routes.py create_checkout_session": "each kind of payment asks for a permission, in_person or is_verified_owner",
    "registry/routes.py list_modules": BY_PERMISSION,
    "sign_in/session_routes.py me": "says whose token it is; the contact details are left out for one",
    "sign_in/sso.py o365_reauth_start": "only sends the browser on to Microsoft, where the person signs in",
    "sla/__init__.py _require_sla_viewer": BY_PERMISSION,
}


def _field(node):
    """The thing and the field of `thing["field"]` and `thing.get("field")`."""
    if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant):
        return ast.unparse(node.value), node.slice.value
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "get" and node.args and isinstance(node.args[0], ast.Constant):
        return ast.unparse(node.func.value), node.args[0].value
    return "", ""


def _name(node):
    """The name that is used, by itself or on something."""
    return node.id if isinstance(node, ast.Name) else node.attr if isinstance(node, ast.Attribute) else ""


def _own(function):
    """The nodes of a function without those of a function inside it."""
    waiting = list(ast.iter_child_nodes(function))
    while waiting:
        node = waiting.pop()
        yield node
        if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            waiting += ast.iter_child_nodes(node)


def _without_dicts(part):
    waiting = [part]
    while waiting:
        node = waiting.pop()
        yield node
        waiting += [child for child in ast.iter_child_nodes(node) if not isinstance(child, ast.Dict)]


def _given(nodes):
    """Each name that is given a value, with the value."""
    for node in nodes:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Tuple) and isinstance(node.value, ast.Tuple):
                    yield from ((ast.unparse(t), v) for t, v in zip(target.elts, node.value.elts, strict=False))
                else:
                    yield ast.unparse(target), node.value
        elif isinstance(node, ast.NamedExpr):
            yield node.target.id, node.value


def _asks_in_person(value):
    return any(isinstance(n, ast.Call) and _name(n.func) == "in_person" for n in ast.walk(value))


def _compares_who(function):
    """Whether it compares the id, name or address of whoever is signed in, without having asked `in_person`."""
    nodes = list(_own(function))
    given = list(_given(nodes))
    here_themselves = {name for name, value in given if _asks_in_person(value)}

    def says_who(part, also=()):
        for node in _without_dicts(part):  # a row that is written names who wrote it
            thing, field = _field(node)
            if field in WHO and PERSON.search(thing) and thing not in here_themselves:
                return True
            if isinstance(node, ast.Name) and node.id in also:
                return True
        return False

    copies = {name for name, value in given if says_who(value)}
    for node in nodes:
        if isinstance(node, ast.Compare) and isinstance(node.ops[0], ast.Eq | ast.NotEq | ast.In | ast.NotIn):
            sides = [node.left, *node.comparators]
        elif isinstance(node, ast.Call) and _name(node.func) == "same_person":
            sides = node.args
        else:
            continue
        if any(says_who(side, copies) for side in sides):
            return True
        fields = [_field(n) for side in sides for n in ast.walk(side)]
        if any(field in WHO for _, field in fields) and any(WHOSE.search(str(field)) for _, field in fields) \
                and not any(thing in here_themselves for thing, _ in fields):
            return True
    return False


def _asks_who(function):
    """Whether it asks who is signed in and keeps the answer for a token too."""
    nodes = list(_own(function))
    inside = {id(n) for node in nodes if isinstance(node, ast.Call) and _name(node.func) == "in_person" for n in ast.walk(node)}
    return any(_name(n) in ("current_user", "require_authenticated")
               and id(n) not in inside for n in nodes)


@cache
def _functions():
    """Every function of the app but those that say who is signed in."""
    return [(f"{path.relative_to(APP).as_posix()} {node.name}", node) for path in sorted(APP.rglob("*.py")) if path != APP / "auth" / "sessions.py"
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))) if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)]


def _check(found, listed, what):
    unlisted = "".join(f"\n  {name}" for name in sorted(found - set(listed)))
    assert not unlisted, (
        f"These {what}, so a token could do there what its permissions do not say. Ask in_person() (app/auth/sessions.py), or add the function "
        f"to this list with the permission that covers it:{unlisted}")
    assert set(listed) - found == set(), "listed, but no longer there"


def test_whose_a_record_is_counts_only_for_someone_there_in_person():
    _check({name for name, node in _functions() if _compares_who(node)}, COMPARES, "compare who is signed in")


def test_who_is_signed_in_is_asked_in_person():
    _check({name for name, node in _functions() if _asks_who(node)}, ASKS, "ask who is signed in")


@pytest.mark.parametrize(("code", "found"), [
    ('return row["owner_user_id"] == user["id"]', True),
    ('return page.user.get("email") == row["email"]', True),
    ('mine = (user.get("email") or "").lower()\n    return mine == row["email"]', True),
    ('return same_person(doc["uploaded_by"], user["username"])', True),
    ('return row["owner_user_id"] != member["id"]', True),
    ('user = in_person(user)\n    return bool(user) and row["owner_user_id"] == user["id"]', False),
    ('return (here := in_person(user)) and here["id"] == row["owner_user_id"]', False),
    ('number = insert({"made_by": user["id"]})\n    return number == row["id"]', False),
    ('return row["id"] == other["id"]', False),
])
def test_a_comparison_is_found(code, found):
    function, = ast.parse(f"def f(user, row):\n    {code}").body
    assert _compares_who(function) == found


@pytest.mark.parametrize(("code", "found"), [
    ("user = current_user(request)", True),
    ("user = sessions.current_user(request) or {}", True),
    ("user = run(current_user, request)", True),
    ("user = in_person(current_user(request))", False),
    ("user = sessions.in_person(sessions.current_user(request)) or {}", False),
])
def test_asking_who_is_signed_in_is_found(code, found):
    function, = ast.parse(f"def f(request):\n    {code}").body
    assert _asks_who(function) == found
