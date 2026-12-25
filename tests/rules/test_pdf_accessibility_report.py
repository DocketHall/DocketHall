"""The results for DocketHall's PDFs never claim more than the tests showed."""

import json

import pytest

import pdf_a11y_results as report

SCRIPT_ONLY = {"id": "1.4.3", "needs": ["script"], "checks": ["contrast"]}
CLEAN = {"contrast": [], "order": []}


@pytest.mark.parametrize(("criterion", "found", "result"), [
    (SCRIPT_ONLY, CLEAN, "Passed"),
    (SCRIPT_ONLY, None, "Not tested"),  # the kind has no sample
    (SCRIPT_ONLY, {}, "Not tested"),  # the check did not run
    (SCRIPT_ONLY, {"contrast": ["pale words"]}, "Did not pass"),
    ({"id": "1.3.2", "needs": ["script", "person"], "checks": ["order"]}, CLEAN, "Not tested"),
    ({"id": "1.3.3", "needs": ["judge"]}, CLEAN, "Not tested"),
    ({"id": "2.3.1", "doesNotApply": "Nothing flashes."}, None, "Does not apply"),
])
def test_a_criterion_passes_only_when_every_way_of_testing_it_was_used(criterion, found, result):
    assert report.result_for(criterion, found) == result


def test_what_is_listed_as_not_applying_may_not_be_found():
    with pytest.raises(ValueError, match="listed as not applying"):
        report.result_for({"id": "3.3.2", "doesNotApply": "No fields.", "checks": ["fields"]}, {"fields": ["a field"]})


def test_the_saved_results_follow_the_criteria():
    saved = json.loads(report.PUBLISHED.read_text(encoding="utf-8"))
    kinds, criteria = report.load_criteria()
    assert [k["id"] for k in saved["kinds"]] == [k["id"] for k in kinds]
    assert [r["id"] for r in saved["criteria"]] == [c["id"] for c in criteria]
    by_id = {c["id"]: c for c in criteria}
    for row in saved["criteria"]:
        rule = by_id[row["id"]]
        assert set(row["results"]) == {k["id"] for k in kinds}
        for result in row["results"].values():
            assert result in report.RESULTS
            if "doesNotApply" in rule:
                assert result == "Does not apply", row["id"]
            else:
                assert result != "Does not apply", row["id"]
                assert result != "Passed" or rule["needs"] == ["script"], row["id"]


def test_the_statement_shows_the_saved_results():
    saved = json.loads(report.PUBLISHED.read_text(encoding="utf-8"))
    assert report.published_table(saved) in report.STATEMENT.read_text(encoding="utf-8")
