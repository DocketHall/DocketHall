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

"""What the accessibility statements say about uploads, testing and requests is what the code and saved results show."""
import io
import json
import re
from unittest.mock import MagicMock

from fastapi import HTTPException
from pypdf import PdfReader, PdfWriter
import pytest

from app.saving.ask_first import AskFirst
from app.modules.communications.pages.accessibility_results import saved_results, summary
from app.modules.communications.pages.statement import statement_template
from app.pdf.ua import render_pdf_ua
from app.pdf_accessibility import companions
from app.registry import stored_pdf_kinds
from tests.support.paths import REPO

CITY = statement_template()["body"]
PROJECT = (REPO / "docs/ACCESSIBILITY_STATEMENT.md").read_text(encoding="utf-8")
CLERK, ADMIN = {"role": "clerk", "username": "clerk"}, {"role": "admin", "username": "admin"}
# How the statements name the place where each kind of stored file is added
PLACES = {
    "agenda_document": "meeting packets", "agenda_packet": "meeting packets", "agenda_minutes": "meeting packets",
    "notice": "city notices", "codification": "the city code", "record": "public records",
    "permit_document": "permit", "complaint_document": "complaint", "contractor_document": "contractor",
    "property_survey": "property survey", "records_response": "records request",
}


def _line(text, words):
    [line] = [line for line in text.splitlines() if words in line]
    return line


def _pdf(locked=False):
    raw = render_pdf_ua("Snow removal", "<h1>Snow</h1><p>Enough words to count as text on this page.</p>")
    if not locked:
        return raw
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(raw)))
    writer.encrypt(user_password="", owner_password="owner")
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


@pytest.fixture
def accepted(monkeypatch):
    """Whether a file gets in under each setting, and for an administrator with a reason under the strict one."""
    monkeypatch.setattr(companions, "record_audit", lambda *args, **more: None)

    def ask(raw, filename):
        def gets_in(policy, user):
            conn = MagicMock()
            conn.execute.return_value.fetchone.return_value = {
                "publish_policy": policy, "remediation_sla_days": 5, "updated_by": "", "updated_at": None, "compliance_date": None,
            }
            pdf = filename.endswith(".pdf")
            enforce = companions.enforce_pdf_upload_policy if pdf else companions.enforce_document_upload_policy
            try:
                enforce(conn, user, "record", 0, raw, filename=filename)
            except AskFirst as asked:
                return bool(asked.question["reason"])
            except HTTPException:
                return False
            return True

        return gets_in("advisory", CLERK), gets_in("strict", CLERK), gets_in("strict", ADMIN)

    return ask


@pytest.mark.parametrize("text", [CITY, PROJECT], ids=["city", "project"])
def test_files_said_to_be_always_refused_are_and_a_locked_pdf_is_not_one(accepted, text):
    line = _line(text, "are too damaged or complex to check")
    for old in (".doc", ".xls", ".ppt"):
        assert old in line and accepted(b"x", f"fees{old}") == (False, False, False)
    assert accepted(b"%PDF-1.7\nnot really", "a.pdf") == (False, False, False)
    # The line says that a locked PDF counts as one that fails: the setting or an administrator can let it in.
    assert re.search(r"A locked PDF cannot be checked, and counts as a (file that fails|failing file)\.", line)
    assert accepted(_pdf(locked=True), "a.pdf") == (True, False, True)
    assert accepted(_pdf(), "a.pdf") == (True, True, True)


@pytest.mark.parametrize("text", [CITY, PROJECT], ids=["city", "project"])
def test_every_kind_of_stored_file_is_named_among_those_refused_or_those_warned_about(text):
    refused = re.search(r"files added to (.+?) are checked", text)[1]
    warned = re.search(r"(?i)permit, .+? files", text)[0].lower().replace("-", " ")
    kinds = [kind for _, kind in stored_pdf_kinds()]
    assert {kind.source_type for kind in kinds} == set(PLACES)  # a new kind needs a place here and in both statements
    for kind in kinds:
        place = PLACES[kind.source_type]
        assert (place in warned) if kind.check_only else (place in refused), kind.source_type


def test_the_answer_time_is_the_one_a_city_starts_with():
    conn = MagicMock()
    conn.execute.return_value.fetchone.return_value = None
    days = companions.get_pdf_settings_row(conn)["remediation_sla_days"]
    assert f"We aim to answer within {days} business days, unless" in _line(PROJECT, "**Response Commitment:**")


def test_the_number_of_tasks_voiceover_was_used_for_is_the_recorded_one():
    evidence = json.loads((REPO / "e2e/voiceover/results.json").read_text(encoding="utf-8"))["evidence"]
    tasks = [name for name, row in evidence.items() if name.startswith("voiceover-") and "4.1.3" in row["criteria"]]
    assert f"the status messages of only {len(tasks)} tasks." in PROJECT


def test_the_summary_always_names_what_was_not_tested():
    conn = MagicMock()
    conn.execute.return_value.fetchone.return_value = ["America/Chicago"]
    said = summary(conn).splitlines()
    assert "- Physical phones were not tested." in said
    assert any("Screen readers for Windows were not tested." in line for line in said)
    assert any("Windows screen readers and Adobe Acrobat were not tested." in line for line in said)


def test_both_summaries_give_wcag_2_1_the_same_number_of_criteria():
    conn = MagicMock()
    conn.execute.return_value.fetchone.return_value = ["America/Chicago"]
    said = summary(conn)
    assert "4.1.1" not in {row["id"] for row in saved_results()["criteria"]} and "One of them, 4.1.1 Parsing, is not counted" in said
    assert "which the federal ADA rule requires, has 50 criteria." in said and "Of the other 49:" in said
    assert "WCAG 2.1 has 50 Level A and AA criteria" in said
