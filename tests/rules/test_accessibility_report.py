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

CRITERIA = [{"id": "2.4.7", "title": "Focus Visible", "level": "AA", "needs": ["page"]}]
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


def test_a_criterion_that_needs_a_screen_reader_too_is_partly_tested_until_it_was_heard():
    both = [{**CRITERIA[0], "needs": ["page", "screen reader"]}]
    seen = {**page(), **CAUGHT}
    [row] = report.criterion_results(seen, both)
    assert row["result"] == "Partly tested"
    assert "Still to test with VoiceOver" in report.build_report([row], "abc", "today")
    heard = {
        "voiceover-sign-in": {"state": "sign in", "criteria": ["2.4.7"], "problems": []},
        "fault-heard": {"criterion": "2.4.7", "way": "screen reader", "fault": "silent", "caught": True},
    }
    assert result({**seen, **heard}, both) == "Passed"


HEARD_RUN = {
    "tested": "2026-12-24T22:00:00Z", "macOS": "26.2", "browser": "WebKit 26.4", "commit": "0123abcd plus uncommitted changes",
    "appBuilt": "Thu, 24 Dec 2026 21:47:29 GMT",
    "evidence": {
        "voiceover-sign-in": {"state": "sign in", "criteria": ["2.4.7"], "problems": [], "waiting": []},
        "fault-voiceover-silent": {"criterion": "2.4.7", "way": "screen reader", "fault": "silent", "caught": True},
    },
}


def written_report(tmp_path, monkeypatch, voiceover):
    """Run the script on one clean page and these VoiceOver results; return the report."""
    (tmp_path / "in").mkdir()
    for name, value in {**page(), **CAUGHT}.items():
        (tmp_path / "in" / f"{name}.json").write_text(json.dumps(value), encoding="utf-8")
    (tmp_path / "criteria.json").write_text(json.dumps([{**CRITERIA[0], "needs": ["page", "screen reader"]}]), encoding="utf-8")
    if voiceover is not None:
        (tmp_path / "heard.json").write_text(voiceover, encoding="utf-8")
    monkeypatch.setattr(report, "CRITERIA", tmp_path / "criteria.json")
    monkeypatch.setattr("sys.argv", [
        "report", "--input", str(tmp_path / "in"), "--voiceover", str(tmp_path / "heard.json"), "--out", str(tmp_path / "out"),
    ])
    report.main()
    return (tmp_path / "out" / "WCAG_RESULTS.md").read_text(encoding="utf-8")


def test_saved_voiceover_results_count_and_the_report_says_where_they_came_from(tmp_path, monkeypatch):
    text = written_report(tmp_path, monkeypatch, json.dumps(HEARD_RUN))
    assert "| 2.4.7 Focus Visible | AA | Passed | in a browser, with VoiceOver |" in text
    assert "used on 2026-12-24, on macOS 26.2 with WebKit 26.4, at commit `0123abcd plus uncommitted changes`" in text
    assert "Windows screen readers, such as NVDA and JAWS, were not tested." in text


def test_without_saved_voiceover_results_the_report_says_it_was_not_used(tmp_path, monkeypatch):
    text = written_report(tmp_path, monkeypatch, None)
    assert "| 2.4.7 Focus Visible | AA | Partly tested |" in text
    assert "**VoiceOver:** not used." in text


@pytest.mark.parametrize("damaged", ["{", "[]", json.dumps({"evidence": {}})])
def test_damaged_voiceover_results_stop_the_report(tmp_path, monkeypatch, damaged):
    with pytest.raises(ValueError, match="VoiceOver results"):
        written_report(tmp_path, monkeypatch, damaged)


@pytest.mark.parametrize(("change", "expected"), [
    ({"voiceover-sign-in": {"waiting": ["2.4.7"]}}, "Partly tested"),  # a test that never ran
    ({"fault-voiceover-silent": {"caught": False}}, "Partly tested"),
    ({"voiceover-sign-in": {"problems": [{"criterion": "2.4.7", "what": "said nothing"}]}}, "Did not pass"),
])
def test_a_voiceover_run_that_went_wrong_is_not_a_pass(change, expected):
    heard = {name: {**value, **change.get(name, {})} for name, value in HEARD_RUN["evidence"].items()}
    both = [{**CRITERIA[0], "needs": ["page", "screen reader"]}]
    assert result({**page(), **CAUGHT, **heard}, both) == expected


def test_something_nobody_has_judged_yet_is_not_a_pass():
    reading = [{**CRITERIA[0], "needs": ["judge"]}]
    exam = {"fault-exam": {"criterion": "2.4.7", "way": "judge", "fault": "vague link", "caught": True}}
    read = {"judge-home": {"state": "/", "criteria": ["2.4.7"], "problems": [], "waiting": ["2.4.7"]}}
    read["judge-home"]["items"] = [{"criterion": "2.4.7", "evidence": "Link \"RSS\""}]
    [row] = report.criterion_results({**exam, **read}, reading)
    assert row["result"] == "Not tested"
    assert 'nobody has judged yet: 1, such as: Link "RSS"' in report.build_report([row], "abc", "now")
    read["judge-home"].update(waiting=[], items=[])
    assert result({**exam, **read}, reading) == "Passed"


def test_a_criterion_that_does_not_apply_says_why():
    [row] = report.criterion_results({}, [{"id": "1.2.4", "title": "Captions (Live)", "level": "AA", "doesNotApply": "Nothing is live."}])
    assert row["result"] == "Does not apply"
    assert "Nothing is live." in report.build_report([row], "abc", "today")


def test_wcag_2_1_and_2_2_are_counted_separately():
    criteria = [*CRITERIA, {"id": "2.5.8", "title": "Target Size (Minimum)", "level": "AA", "needs": ["page"], "newIn": "2.2"}]
    text = report.build_report(report.criterion_results({**page(), **CAUGHT}, criteria), "abc", "today")
    assert "**WCAG 2.2:** 2 criteria. Passed: 1," in text
    assert f"**AI judge:** {report.JUDGE} read" in text
    assert "**WCAG 2.1:** 1 criteria. Passed: 1," in text
    assert "| 2.5.8 Target Size (Minimum) (new in 2.2) |" in text


def test_results_that_cannot_be_read_stop_the_report():
    with pytest.raises(ValueError, match="state-home"):
        report.criterion_results({"state-home": {"error": "cut short"}}, CRITERIA)


def test_every_level_a_and_aa_criterion_of_wcag_2_2_has_a_line():
    criteria = json.loads(report.CRITERIA.read_text(encoding="utf-8"))
    assert len({c["id"] for c in criteria}) == 55
    assert sum(c.get("newIn") == "2.2" for c in criteria) == 6
    assert [sum(c["level"] == level for c in criteria) for level in ("A", "AA")] == [31, 24]


def test_the_projects_statement_shows_the_saved_results():
    saved = json.loads(report.PUBLISHED.read_text(encoding="utf-8"))
    statement = report.STATEMENT.read_text(encoding="utf-8")
    assert report.with_table(statement, saved) == statement, "run e2e/a11y/tools/generate_a11y_evidence.py --publish"
    assert [r["id"] for r in saved["criteria"]] == [c["id"] for c in json.loads(report.CRITERIA.read_text(encoding="utf-8"))]


def test_residents_are_told_that_a_criterion_tested_in_part_is_not_tested():
    both = [{**CRITERIA[0], "needs": ["page", "screen reader"]}]
    [row] = report.to_publish(report.criterion_results({**page(), **CAUGHT}, both), "abc", "2026-12-24T12:00:00Z")["criteria"]
    assert (row["result"], row["note"]) == ("Not tested", "Still to test with VoiceOver.")


def test_a_failure_cannot_be_published_without_saying_what_it_means():
    failed = report.criterion_results({**page("no ring"), **CAUGHT}, CRITERIA)
    with pytest.raises(ValueError, match="what that means for a person"):
        report.to_publish(failed, "abc", "now")
    failed[0]["failure"] = "You cannot see which button is selected."
    assert report.to_publish(failed, "abc", "now")["criteria"][0]["note"] == "You cannot see which button is selected."
