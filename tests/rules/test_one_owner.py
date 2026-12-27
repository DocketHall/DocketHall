"""Rules that have one owner on the server: docs/decisions/0004-one-owner-per-rule.md. Each check fails on a new copy."""

import ast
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
    assert _calls(_trees()["file_use.py"], "remove_storage_objects"), "The check no longer finds the calls"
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
            if isinstance(node, ast.keyword) and node.arg == "media_type" and "text/csv" in ast.unparse(node.value) and name != "csv_utils.py":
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
    assert readers == {"csv_utils.py", "modules/agendas/agenda_pdf/doc_renderers.py"}, "Use csv_utils.read_csv_upload"


# What the public can send without being asked. Anyone can send many, so each email to staff about one passes the shared limit.
SENT_IN_BY_THE_PUBLIC = {
    "agendas_public_comment", "agendas_speaker_signup", "blog_comment_pending", "complaints_submitted", "complaints_work_order",
    "forms_submitted", "notices_responses", "pdf_remediation_request", "records_foia",
}


def test_one_limit_decides_whether_staff_are_emailed_about_a_submission():
    limited, timers, unlimited = set(), [], []
    for name, tree in _trees().items():
        limited |= {ast.literal_eval(call.args[1]) for call in _calls(tree, "may_email_staff")}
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
    assert owners == {"civic_time.py", "modules/permits/contractors.py"}, "Use civic_time.on_show"
    records = {name for name, tree in _trees().items() for text in ast.walk(tree) if isinstance(text, ast.Constant)
               and isinstance(text.value, str) and "NOT auto_unpublish_on_expire" in text.value}
    assert records == {"modules/records/queries.py"}, "Use PUBLIC_RECORDS in modules/records/queries.py"
