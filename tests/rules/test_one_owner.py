"""Rules that have one owner on the server: docs/decisions/0004-one-owner-per-rule.md. Each check fails on a new copy."""

import ast
import re
from functools import cache

from tests.support.paths import REPO

APP = REPO / "api" / "app"


@cache
def _trees():
    return {path.relative_to(APP).as_posix(): ast.parse(path.read_text(encoding="utf-8")) for path in sorted(APP.rglob("*.py"))}


def _calls(tree, name):
    """Each call of a function of this name, by itself or on something."""
    return [node for node in ast.walk(tree) if isinstance(node, ast.Call) and ast.unparse(node.func).split(".")[-1] == name]


def test_modules_ask_whether_a_file_is_used_before_they_delete_it():
    """A copy that was made for a change that then failed is in no record yet, so an ``except`` may delete it at once."""
    found = []
    for name, tree in _trees().items():
        if not name.startswith("modules/"):
            continue
        after_failure = {id(node) for handler in ast.walk(tree) if isinstance(handler, ast.ExceptHandler) for node in ast.walk(handler)}
        found += [f"\n  {name}:{call.lineno}" for call in _calls(tree, "remove_storage_objects") if id(call) not in after_failure]
    assert _calls(_trees()["registry/file_use.py"], "remove_storage_objects"), "The check no longer finds the calls"
    assert not found, f"Another record may name the same file. Use file_use.remove_unused_files:{''.join(found)}"


# Spreadsheets that say nothing about any person. Every other one is in the audit log.
ABOUT_NOBODY = {
    "public_performance_csv", "export_operational_report_csv", "download_bills_csv_template", "download_parcel_import_template",
    "download_contractor_import_template", "download_permit_import_template", "download_utility_csv_template",
}


def test_spreadsheets_are_offered_and_logged_in_one_place():
    by_hand, unlogged = [], set()
    for name, tree in _trees().items():
        for node in ast.walk(tree):
            if isinstance(node, ast.keyword) and node.arg == "media_type" and "text/csv" in ast.unparse(node.value) and name != "answers/csv_utils.py":
                by_hand.append(f"\n  {name}:{node.value.lineno}")
            elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                logs = [word.value for call in _calls(node, "csv_download") for word in call.keywords if word.arg == "log"]
                unlogged |= {node.name for log in logs if isinstance(log, ast.Constant)}
    assert not by_hand, f"Use csv_utils.csv_download:{''.join(by_hand)}"
    assert unlogged == ABOUT_NOBODY, "Give csv_download a line for the audit log, or say here that the file is about nobody"


def test_uploaded_spreadsheets_are_read_in_one_place():
    """The other reader draws a table from an attachment of an agenda, which saves nothing."""
    readers = {name for name, tree in _trees().items() if _calls(tree, "DictReader")
               or "csv.reader(" in ast.unparse(tree)}
    assert readers == {"answers/csv_utils.py", "modules/agendas/agenda_pdf/doc_renderers.py"}, "Use csv_utils.read_csv_upload"


# What the public can send without being asked. Anyone can send many, so each email to staff about one passes the shared limit.
SENT_IN_BY_THE_PUBLIC = {
    "agendas_public_comment", "agendas_speaker_signup", "blog_comment_pending", "complaints_submitted", "complaints_work_order",
    "forms_submitted", "notices_responses", "pdf_remediation_request", "records_foia",
}


def test_one_limit_decides_whether_staff_are_emailed_about_a_submission():
    limited, timers, unlimited = set(), [], []
    for name, tree in _trees().items():
        limited |= {ast.literal_eval(call.args[2]) for call in _calls(tree, "may_email_staff")}
        # The city code import has a time limit for one job, which is no wait between two emails.
        if name.startswith("modules/") and not name.startswith("modules/codification/"):
            timers += [f"\n  {name}:{call.lineno}" for call in _calls(tree, "monotonic")]
        for node in ast.walk(tree):
            if not isinstance(node, ast.FunctionDef):
                continue
            sender_known = any(a.annotation and ast.unparse(a.annotation) == "Request" for a in [*node.args.args, *node.args.kwonlyargs])
            if node.name == "contest_public_citation":  # a citation is contested once, so nobody can send many
                continue
            if sender_known and _calls(node, "send_notification_email") and not _calls(node, "may_email_staff"):
                unlimited.append(f"\n  {name}:{node.name}")
    assert limited == SENT_IN_BY_THE_PUBLIC
    assert not timers, f"Use public_limits.may_email_staff in place of a timer:{''.join(timers)}"
    assert not unlimited, f"Ask public_limits.may_email_staff before the email to staff:{''.join(unlimited)}"


def test_what_the_public_may_see_now_is_decided_in_one_place_for_each_kind():
    """``on_show`` is for photos, notices and posts. A contractor's insurance date is about work, not about what is on show."""
    owners = {name for name, tree in _trees().items() for text in ast.walk(tree)
              if isinstance(text, ast.Constant) and isinstance(text.value, str) and "expires_at IS NULL OR" in text.value}
    assert owners == {"values/civic_time.py", "modules/permits/contractors/licenses.py"}, "Use civic_time.on_show"
    records = {name for name, tree in _trees().items() for text in ast.walk(tree) if isinstance(text, ast.Constant)
               and isinstance(text.value, str) and "NOT auto_unpublish_on_expire" in text.value}
    assert records == {"modules/records/queries.py"}, "Use PUBLIC_RECORDS in modules/records/queries.py"


def _said(node):
    """The names an argument can stand for. A part that is only known as the program runs becomes ``*``."""
    if node is None:
        return [""]
    if isinstance(node, ast.IfExp):
        return _said(node.body) + _said(node.orelse)
    if isinstance(node, ast.JoinedStr):
        return ["".join(part.value if isinstance(part, ast.Constant) else "*" for part in node.values)]
    return [node.value] if isinstance(node, ast.Constant) else ["*"]


def _audit_names():
    """tests/rules/audit_names.txt as {kind of thing: [what is done to it]}."""
    names = {}
    for line in (REPO / "tests" / "rules" / "audit_names.txt").read_text(encoding="utf-8").splitlines():
        if line.startswith("["):
            names[line.strip("[]")] = actions = []
        elif line and not line.startswith("#"):
            actions.append(line)
    return names


def test_the_audit_log_has_one_name_for_each_thing_and_action():
    from app.audit.names import OLD_ACTIONS, OLD_TARGETS

    names = _audit_names()

    used, unlisted = set(), []
    for name, tree in _trees().items():
        for call in [*_calls(tree, "record_audit"), *_calls(tree, "record_event"), *_calls(tree, "Downloaded")]:
            given = {word.arg: word.value for word in call.keywords}
            action, target = (given.get(word) or (call.args[at] if len(call.args) > at else None)
                              for word, at in (("action", 1), ("target_type", 2)))
            for kind in _said(target):
                for done in _said(action):
                    if "*" in kind or "*" in done:
                        continue
                    used.add((kind, done))
                    if done not in names.get(kind, ()):
                        unlisted.append(f"\n  {name}:{call.lineno} {kind} {done}")
    assert not unlisted, f"Use a name in audit_names.txt, or add one that says something new:{''.join(unlisted)}"
    listed = {(kind, done) for kind, actions in names.items() for done in actions}
    assert listed == used, f"Nothing uses these any more: {sorted(listed - used)}"
    actions = {done for _, done in listed}
    assert not actions & OLD_ACTIONS.keys() and actions >= set(OLD_ACTIONS.values())
    assert not names.keys() & OLD_TARGETS.keys() and names.keys() >= set(OLD_TARGETS.values())
    # "update" and "updated", or "user" and "users", are one thing with two names.
    for group in (actions, names.keys()):
        short = [re.sub(r"(d|s)$", "", word) for word in group]
        assert not {word for word in short if short.count(word) > 1}


def test_a_lookup_by_number_slows_down_guessing():
    """Asks each public lookup for the visitor, which only lookup_guard needs. test_lookup_limits.py tries them all."""
    lookups, unguarded = 0, []
    for name, tree in _trees().items():
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and any("public-lookup" in ast.unparse(route) for route in node.decorator_list):
                lookups += 1
                if "request" not in [a.arg for a in node.args.args]:
                    unguarded.append(f"\n  {name}:{node.name}")
    assert lookups == 6, "Try the new lookup in tests/platform/test_lookup_limits.py too"
    assert not unguarded, f"Find the record through a NumberGuard:{''.join(unguarded)}"


def test_one_function_decides_who_may_open_a_permit():
    """A comparison in SQL, such as the condition for My Permits, is not found by this."""
    found = [f"\n  {name}:{node.lineno}" for name, tree in _trees().items() for node in ast.walk(tree)
             if isinstance(node, ast.Compare) and name != "modules/permits/access.py"
             and "applicant_user_id" in ast.unparse(node) and "user['id']" in ast.unparse(node)]
    assert not found, f"Use access.check_permit_access:{''.join(found)}"


def test_a_contractors_registration_is_changed_in_one_place():
    found = {name for name, tree in _trees().items() if "UPDATE contractor_licenses" in ast.unparse(tree)
             or any("contractor_licenses" in ast.unparse(call) for call in _calls(tree, "update_row"))}
    assert found == {"modules/permits/contractors/changes.py"}, "Use contractor_changes.save_contractor"


def test_each_history_is_written_in_one_place():
    owners = {"permit_activity_log": "modules/permits/activity.py", "code_revisions": "modules/codification/queries.py"}
    for table, owner in owners.items():
        found = {name for name, tree in _trees().items() if f"INSERT INTO {table}" in ast.unparse(tree)
                 or any(table in ast.unparse(call) for call in _calls(tree, "insert_row"))}
        assert found == {owner}


def test_a_permits_number_is_made_in_one_place():
    found = {name for name, tree in _trees().items() for node in ast.walk(tree)
             if isinstance(node, ast.JoinedStr) and ast.unparse(node)[2:].startswith("PRM-{")}
    assert found == {"modules/permits/applications/queries.py"}, "Use application_queries.give_number"


def test_a_public_form_answers_by_email_in_one_place():
    """The others do more than say that something arrived: they hold a place, or ask that a link be opened."""
    limited = {name for name, tree in _trees().items() if _calls(tree, "check_public_confirm_email_rate_limit")}
    assert limited == {
        "messages/receipts.py", "subscriptions/__init__.py", "modules/reservations/program_mail.py", "modules/reservations/reservation_requests.py",
        "modules/spots/buying.py",
    }, "Use receipts.send_receipt"


# Files allowed to inspect raw role == "admin" on stored/target rows (not caller privilege checks).
_ROLE_ADMIN_ALLOWLIST = {
    "auth/sessions.py",
    "accounts/users.py",
    "backup/restore_checks.py",
    "modules/permits/review/reviewers.py",
}


def _operand_mentions_role(node: ast.AST) -> bool:
    for part in ast.walk(node):
        if isinstance(part, ast.Name) and part.id == "role":
            return True
        if isinstance(part, ast.Constant) and part.value == "role":
            return True
    return False


def test_admin_privilege_is_checked_in_one_place():
    """Caller admin checks must use auth.sessions.is_full_admin so scoped admin PATs are never treated as full admins."""
    found = []
    for name, tree in _trees().items():
        if name in _ROLE_ADMIN_ALLOWLIST:
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.Compare):
                continue
            operands = [node.left, *node.comparators]
            has_admin = any(isinstance(op, ast.Constant) and op.value == "admin" for op in operands)
            if has_admin and any(_operand_mentions_role(op) for op in operands):
                found.append(f"\n  {name}:{node.lineno}")
    assert not found, f"Use auth.sessions.is_full_admin(user) instead of checking role == 'admin':{''.join(found)}"


def test_ending_sessions_revokes_personal_access_tokens():
    """Every path that ends all sessions (or all other sessions) for a user must also revoke their PATs."""
    uq_tree = _trees()["auth/user_queries.py"]
    end_fn = next(n for n in uq_tree.body if isinstance(n, ast.FunctionDef) and n.name == "end_sessions")
    end_src = ast.unparse(end_fn)
    assert "DELETE FROM sessions" in end_src and "UPDATE personal_access_tokens" in end_src, (
        "user_queries.end_sessions must delete sessions and revoke personal_access_tokens"
    )
    direct_deletes = [
        name for name, tree in _trees().items()
        if name not in {"auth/user_queries.py", "auth/session_queries.py"}
        and "DELETE FROM sessions WHERE user_id" in ast.unparse(tree)
    ]
    assert not direct_deletes, f"Use user_queries.end_sessions instead of deleting sessions directly: {direct_deletes}"
    unrevoked = []
    for name, tree in _trees().items():
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
                and _calls(node, "end_other_sessions")
                and not _calls(node, "revoke_all_tokens")
            ):
                unrevoked.append(f"\n  {name}:{node.name}")
    assert not unrevoked, f"Call revoke_all_tokens alongside end_other_sessions:{''.join(unrevoked)}"


def test_client_ip_is_read_in_one_place():
    """Only rate_limit.get_client_ip, the auth/tokens.py fallback, and /api/ready may touch request.client.host."""
    readers = set()
    for name, tree in _trees().items():
        for node in ast.walk(tree):
            if not isinstance(node, ast.Attribute) or node.attr != "host":
                continue
            val = node.value
            if (isinstance(val, ast.Name) and val.id == "client") or (isinstance(val, ast.Attribute) and val.attr == "client"):
                readers.add(name)
    assert readers == {"limits/rate_limit.py", "auth/tokens.py", "main.py"}, (
        f"Use rate_limit.get_client_ip instead of reading client.host directly: {sorted(readers)}"
    )
