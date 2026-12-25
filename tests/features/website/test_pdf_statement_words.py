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

"""What the public accessibility statement says about who tested the PDFs, and what was left out."""
import pytest

from app.modules.communications.pages.accessibility_results import _pdf_judged

LIMITS = "Windows screen readers and Adobe Acrobat were not tested."


def _said(*criteria, judge="A model", voiceover="", new=False):
    rows = [{"id": number, "new_in_2_2": new, "results": dict(zip("abc", results, strict=False))} for number, results in criteria]
    return _pdf_judged({"judge": judge, "voiceover": voiceover, "criteria": rows})


@pytest.mark.parametrize(("criteria", "gaps"), [
    ([("1.1.1", ["Passed", "Passed"])], ""),
    ([("1.1.1", ["Passed"]), ("1.2.1", ["Does not apply"])], ""),
    ([("1.1.1", ["Not tested", "Not tested"])], "Not tested for any kind of PDF: 1.1.1. "),
    ([("1.1.1", ["Passed", "Not tested"])], "Not tested for some kinds: 1.1.1. "),
    ([("1.1.1", ["Not tested"]), ("1.3.1", ["Not tested", "Passed"]), ("1.4.3", ["Passed"]), ("2.1.1", ["Not tested"])],
     "Not tested for any kind of PDF: 1.1.1, 2.1.1. Not tested for some kinds: 1.3.1. "),
])
def test_the_last_line_names_every_gap_and_always_the_limits(criteria, gaps):
    assert _said(*criteria).splitlines()[-1] == f"- {gaps}{LIMITS}"


def test_a_gap_in_what_wcag_2_2_added_is_not_counted_under_2_1():
    assert _said(("2.4.11", ["Not tested"]), new=True).splitlines()[-1] == f"- {LIMITS}"


def test_results_from_scripts_alone_claim_no_judge():
    said = _said(("1.1.1", ["Not tested"]), judge="")
    assert said == "- No person has checked these PDFs. These results come from the script alone, with no screen reader or AI model."


def test_a_judge_is_named_and_a_screen_reader_only_when_one_was_used():
    alone, heard = _said(), _said(voiceover="VoiceOver")
    assert "an AI model, A model, judged" in alone and "No screen reader was used." in alone
    assert "VoiceOver screen reader said" in heard and "No screen reader was used." not in heard
