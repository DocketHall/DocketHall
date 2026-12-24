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

"""The report of WCAG results never claims more than the tests showed."""

import json

import pytest

import generate_a11y_evidence as report

CRITERIA = [{"id": "2.4.7", "title": "Focus Visible", "level": "AA"}]
CAUGHT = {"fault-2.4.7-ring": {"criterion": "2.4.7", "fault": "no ring", "caught": True}}


def page(*problems):
    return {"state-home": {"state": "/", "criteria": ["2.4.7"], "problems": [{"criterion": "2.4.7", "what": w} for w in problems]}}


def result(evidence, criteria=CRITERIA):
    return report.criterion_results(evidence, criteria)[0]["result"]


def test_a_criterion_passes_when_pages_are_clean_and_its_faults_were_caught():
    assert result({**page(), **CAUGHT}) == "Passed"


@pytest.mark.parametrize("evidence", [
    {},
    CAUGHT,  # the check works, but no page was tested
    page(),  # pages were tested by a check that was never shown to work
    {**page(), **CAUGHT, "fault-2.4.7-stop": {"criterion": "2.4.7", "fault": "invisible stop", "caught": False}},
])
def test_missing_evidence_is_not_a_pass(evidence):
    assert result(evidence) == "Not tested"


def test_a_problem_on_one_page_is_reported_with_its_page():
    [row] = report.criterion_results({**page("no visible focus on Save"), **CAUGHT}, CRITERIA)
    assert (row["result"], row["problems"]) == ("Did not pass", [{"page": "/", "what": "no visible focus on Save"}])
    assert "/: no visible focus on Save" in report.build_report([row], "abc", "today")


def test_a_check_that_covers_part_of_a_criterion_says_what_is_left():
    [row] = report.criterion_results({**page(), **CAUGHT}, [{**CRITERIA[0], "stillToTest": "charts"}])
    assert row["result"] == "Partly tested"
    assert "Still to test: charts" in report.build_report([row], "abc", "today")


def test_results_that_cannot_be_read_stop_the_report():
    with pytest.raises(ValueError, match="state-home"):
        report.criterion_results({"state-home": {"error": "cut short"}}, CRITERIA)


def test_every_level_a_and_aa_criterion_of_wcag_2_2_has_a_line():
    criteria = json.loads(report.CRITERIA.read_text(encoding="utf-8"))
    assert len({c["id"] for c in criteria}) == 55
    assert [sum(c["level"] == level for c in criteria) for level in ("A", "AA")] == [31, 24]
