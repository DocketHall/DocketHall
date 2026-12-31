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

"""Rules about permits that are written once. A copy of one drifts from it, so each check here fails on a new copy."""

import re

from tests.support.paths import REPO

APP = REPO / "api" / "app"
PERMITS = APP / "modules" / "permits"
WEB = REPO / "web" / "src" / "modules" / "permits"


def files_with(root, pattern: str, suffix: str = "*.py") -> set[str]:
    """The files under `root` whose text matches, tests left out."""
    found = re.compile(pattern)
    return {
        str(p.relative_to(root)) for p in root.rglob(suffix)
        if "__tests__" not in p.parts and found.search(p.read_text(encoding="utf-8"))
    }


def test_open_checklist_items_are_counted_in_one_place():
    assert files_with(PERMITS, r"""["']pass["'], ["']na["']""") == {"inspections/visit_rules.py"}


def test_only_the_field_inspectors_screen_sends_what_a_device_kept():
    """A draft kept on a device is not a result. `useInspectionSync` and Submit Result tell them apart."""
    assert files_with(WEB, r"\bsendDraft\(", "*.ts*") == {"inspector/useInspectionSync.ts", "inspector/useVisitDrafts.ts", "inspector/InspectionDetail.tsx"}


def test_whose_permit_it_is_is_decided_in_one_place():
    compares_address_with_account = r"(?i)lower\(trim\((\w+\.)?applicant_email\)\)|applicant_email_set_by[\"']\]"
    assert files_with(APP, compares_address_with_account) == {"modules/permits/applications/whose_permit.py"}


def test_only_holds_decides_what_holds_a_permit_back():
    """Approving, issuing and closing ask `holding_back`. A second list lets one way through what another stops."""
    owner = {"status/holds.py"}
    assert files_with(PERMITS, r"permits\.go_past|With Override") <= owner
    assert files_with(PERMITS, r"holding_back\(") <= owner | {"status/changes.py"}
    assert files_with(PERMITS, r"override_(gates|compliance|unpaid_balance|inspections)") == set()
    assert files_with(WEB, r"override_(gates|compliance|unpaid|inspections|reason)|ReadinessCheck", "*.ts*") == set()


def test_a_permit_changes_status_in_one_place():
    """`move_permit` also writes the logs and says what to send. A second writer leaves some of that out."""
    writes = r"(?s)UPDATE permits SET (?:(?!WHERE).)*?(?<![a-z_])status = "
    assert files_with(APP, writes) == {"modules/permits/status/changes.py"}
    assert files_with(APP, r"dispatch_webhook_event\(\s*\"permit.status_changed") == {"modules/permits/status/changes.py"}


def test_who_may_be_given_work_is_asked_in_one_place():
    """An "active staff" query without the permission sends people links that they cannot open."""
    active_staff = r"(?s)is_active = TRUE[^;]{0,120}role NOT IN \('applicant'"
    assert files_with(APP, active_staff) == {"auth/staff.py"}


def test_what_a_visit_is_called_is_decided_in_one_place():
    """An unconfirmed request is not "scheduled". Reading `awaiting_confirmation` elsewhere is how some lists forgot."""
    reads = r"""\[["']awaiting_confirmation["']\]"""
    # inspections.py asks whether staff have just answered the request.
    assert files_with(PERMITS, reads) == {"inspections/visit_rules.py", "inspections/visits.py"}
    assert files_with(WEB, r"awaiting_confirmation", "*.ts*") == set()


def test_the_address_of_a_record_is_written_once():
    """The email about a record opened it, while Action Items and deadline alerts opened only the list it is in."""
    address = r"""["'](/app/?)?#(permits-review|my-permits|complaints-manage|complaints-manage/work_orders|records-repo/foia""" \
              r"""|citations-manage|citations-manage/contests|contractors)(/\{|\?edit=)"""
    owners = {f"modules/{name}/links.py" for name in ("permits", "complaints", "records", "citations")}
    assert files_with(APP, address) == owners


def test_which_permits_wait_is_written_once():
    """Each list had its own statuses for "waits for review", and one had four that no permit can have."""
    assert files_with(PERMITS, r"""["']under_review["'],\s*["'](needs_info|approved)["']""") == {"schema.py", "values.py", "migrations.py", "status/allowed.py"}
    assert files_with(PERMITS, r"""["'](in_review|incomplete|corrections_required)["']""") == set()


def test_only_the_mailer_looks_up_the_acting_persons_address():
    """Each sender left the acting person out for itself, and five forgot. `actor` is required, so mypy finds a sixth."""
    assert files_with(APP, r"not_to=[^,]*(user|own)\b") == set()


def test_the_browsers_status_lists_are_the_servers():
    from app.modules.permits import schema

    text = (WEB / "statuses.ts").read_text(encoding="utf-8")
    lists = dict(re.findall(r"export const (\w+)_STATUSES: string\[\] = \[([^\]]*)\]", text))
    assert len(lists) == text.count("satisfies PermitStatus[]") == 6
    for name, statuses in lists.items():
        assert set(re.findall(r"'(\w+)'", statuses)) == set(getattr(schema, f"{name}_PERMIT_STATUSES")), name
    # Elsewhere in the browser they are used by name.
    copies = files_with(WEB, r"\[\s*'(submitted|approved|issued|denied)',\s*'[^\]]*\]\.includes", "*.ts*")
    assert copies == set()


def test_a_used_license_number_is_refused_in_one_place():
    """Four statements saved one, with four messages. The index in the database decides; `unused_license_number` says so."""
    for name, statements in {"contractors/changes.py": 2, "contractors/self_routes.py": 1}.items():
        text = (PERMITS / name).read_text(encoding="utf-8")
        assert text.count("except UniqueViolation") == (name == "contractors/changes.py"), name  # the one that says so
        assert text.count("with unused_license_number(") == statements, name


# Route files whose deletions ask nothing, and why.
UNASKED_DELETIONS = {
    "link_routes.py": "the link can be added again",
    "fees/routes.py": "a ledger line is money, which asks in its own way",
}


def test_every_deletion_asks_on_the_server():
    """The screens asked in ten wordings, and the assistant and other programs were never asked."""
    for path in PERMITS.rglob("*.py"):
        for route in path.read_text(encoding="utf-8").split("@router.delete(")[1:]:
            body = route.split("\n@router.")[0]
            assert re.search(r"\bask_\w+\(|_ask_\w+\(", body) or str(path.relative_to(PERMITS)) in UNASKED_DELETIONS, f"{path.name}: {body[:80]}"


def test_a_permit_screen_asks_only_about_what_it_alone_knows():
    """Unsaved rows, photos still on the phone and documents not attached yet. The server asks about everything else."""
    assert files_with(WEB, r"\bconfirmAction\(", "*.ts*") == {
        "apply/useApplicationForm.ts", "catalog/CustomFieldsEditor.tsx", "catalog/WorkflowTemplateEditor.tsx",
        "inspector/FieldPhotos.tsx",
    }


def test_no_permit_screen_words_whether_somebody_was_emailed():
    """The server says it in `told`, and `withTold` shows it."""
    assert files_with(WEB, r"was emailed|not emailed|yourself'", "*.ts*") == set()


def test_the_ledger_decides_whether_a_permit_is_paid_or_waived():
    """Setting the word alone left $100 due on a "waived" permit, which was then asked for by email."""
    writes = r"(?s)UPDATE permits SET (?:(?!WHERE).)*?payment_status = "
    # A cancelled purchase gives its whole price back.
    assert files_with(APP, writes) == {f"modules/permits/{name}.py" for name in ("fees/totals", "status/sold_permits")}
    by_hand = files_with(PERMITS, r"set_status_without_ledger\(")
    assert by_hand == {"fees/totals.py", "edits.py"}, "Only for a permit with no fee lines"


def test_every_list_of_permit_statuses_names_real_ones():
    """A prerequisite counted as met when "completed", which no permit can be, and not when closed."""
    import ast

    from app.modules.permits import schema

    real = set(schema.STORED_PERMIT_STATUSES)
    for name in dir(schema):
        if name.endswith("PERMIT_STATUSES"):
            assert set(getattr(schema, name)) <= real, name
    lists = []
    for path in PERMITS.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Set | ast.Tuple | ast.List) and path.name != "schema.py":
                words = {e.value for e in node.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)}
                if len(words) == len(node.elts) and {"approved", "issued"} <= words and not words <= real:
                    lists.append(f"{path.name}:{node.lineno} {sorted(words - real)}")
    assert lists == [], "Take the list from schema.py"


def test_a_renewal_bill_is_found_by_its_number_in_one_place():
    assert files_with(APP, r"REN-LIC-") == {"modules/permits/renewals/bills.py"}


def test_how_renewal_bill_numbers_begin_is_known_in_one_place():
    assert files_with(APP, r"REN-(CTR|COMP)-") <= {"modules/permits/renewals/bills.py"}


def test_starting_a_review_has_one_owner():
    """In Progress on a step left the permit Submitted, while Request Review moved it."""
    assert files_with(PERMITS, r"""== ["']submitted["']""") <= {"status/changes.py"}, "Use status.changes.review_started"


def test_when_an_application_was_sent_in_has_one_owner():
    """The page and the PDF showed when the draft was begun."""
    assert files_with(APP, r"action = 'Submitted'") == {"modules/permits/access.py"}, "Use access.SUBMITTED_AT"
    assert files_with(PERMITS, r"""["']Submitted( At)?["'],.*created_at""") == set()


def test_the_deadline_to_decide_is_worked_out_in_one_place():
    owner = {"catalog/decision_deadline.py"}
    assert files_with(PERMITS, r"timedelta\(days=days\)|def compute_statutory_clock") == owner
    assert files_with(PERMITS, r"compute_statutory_clock\(") <= owner | {"loading.py", "reports/operational.py"}


def test_every_stored_status_says_what_it_may_become():
    from app.modules.permits.schema import PERMIT_STATUSES, STORED_PERMIT_STATUSES
    from app.modules.permits.status.allowed import MAY_BECOME

    assert set(MAY_BECOME) == set(STORED_PERMIT_STATUSES)
    reachable = set().union(*MAY_BECOME.values())
    assert reachable == {*PERMIT_STATUSES, "revoked"}
