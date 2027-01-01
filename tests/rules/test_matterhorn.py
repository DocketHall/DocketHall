"""The Matterhorn run tests what it says: every condition has a way of testing, and every way was shown its fault."""

from collections import Counter
import json
import pathlib
import re

import pytest

import matterhorn
import matterhorn_checks as checks
import matterhorn_exam
import matterhorn_materials
from matterhorn_file import File
import pdf_judge_exam
from tests.support.paths import REPO

ASKED = matterhorn.conditions()


def test_the_list_holds_the_whole_protocol():
    """Its introduction says 136 and 47 for people; its tables hold 137 and 48. See "counts" in conditions.json."""
    assert len(ASKED) == 137
    assert len({one["checkpoint"] for one in ASKED.values()}) == len({number[:2] for number in ASKED}) == 31
    assert Counter(one["how"] for one in ASKED.values()) == {"M": 87, "H": 48, "--": 2}
    assert [number for number, one in ASKED.items() if one["test"].get("no_test")] == ["23-001", "27-001"]


def test_every_condition_names_tests_that_exist():
    for number, one in ASKED.items():
        test = one["test"]
        assert test, number
        assert set(test.get("checks", [])) <= set(checks.CHECKS), number
        assert test.get("absent", "threads") in checks.ABSENT, number
        assert test.get("only_with", "has_tables") in checks.ONLY_WITH, number
        assert test.get("same_as", "01-006") in ASKED, number


def test_the_judge_is_asked_about_each_judged_condition_and_tested_on_it():
    asked = set(matterhorn.judged_conditions())
    prompt = matterhorn.PROMPT.read_text(encoding="utf-8")
    assert set(re.findall(r"^\| (\d\d-\d{3}) \|", prompt, re.MULTILINE)) == asked
    assert {condition for _, condition, good, _ in matterhorn_exam.files() if not good} == asked


def test_every_script_check_finds_its_planted_faults():
    # The release run proves this in the app's image, which is Debian. Other systems have fonts of their own.
    in_the_app = "ID=debian" in pathlib.Path("/etc/os-release").read_text(encoding="utf-8").splitlines()
    assert all(checks.prove(other_fonts=not in_the_app).values())


def test_the_judge_sees_what_a_tag_says_and_what_is_outside_the_tags(tmp_path):
    path = tmp_path / "a.pdf"
    path.write_bytes(pdf_judge_exam._doc("Fees", "<ol><li>One</li></ol><p>Clerk: <span data-tag='Form' title='Date'>&#160;</span></p>"))
    said = matterhorn_materials.describe(path)
    assert "L ListNumbering=Decimal" in said
    assert "Form Role=tv Desc=Date" in said
    assert "the words 'Page 1 of 1', an artifact (Pagination Footer)" in said
    before = matterhorn_materials.fingerprint(path)
    path.write_bytes(checks.retag(path.read_bytes(), "L", checks.drop("/A")))
    assert matterhorn_materials.fingerprint(path) != before


NOTHING, FAULT = [], ["a fault"]


@pytest.mark.parametrize(("test", "rules", "scripts", "said", "expected"), [
    ({"verapdf": ["7.1-1"]}, {"7.1-1": (3, 0)}, {}, None, "Passed"),
    ({"verapdf": ["7.1-1"]}, {"7.1-1": (3, 1)}, {}, None, "Did not pass"),
    ({"verapdf": ["7.1-1"]}, {}, {}, None, "Does not apply"),
    ({"absent": "threads"}, {}, {"threads": NOTHING}, None, "Does not apply"),
    ({"absent": "threads"}, {}, {"threads": FAULT}, None, "Not tested"),
    ({"checks": ["title"], "judge": True}, {}, {"title": NOTHING}, None, "Not tested"),
    ({"checks": ["title"], "judge": True}, {}, {"title": NOTHING}, True, "Passed"),
    ({"checks": ["title"], "judge": True}, {}, {"title": FAULT}, True, "Did not pass"),
    ({"only_with": "has_tables", "judge": True}, {}, {"has_tables": False}, True, "Does not apply"),
    ({"only_with": "has_tables", "judge": True}, {}, {"has_tables": False}, False, "Did not pass"),
    ({"no_test": True}, {}, {}, None, "No test"),
])
def test_a_result_is_never_better_than_its_worst_test(test, rules, scripts, said, expected):
    assert matterhorn.result(test, rules, scripts, {} if said is None else {"judge": said}) == expected


def test_a_rule_that_caught_no_planted_fault_stops_the_report():
    with pytest.raises(SystemExit, match=r"7\.1-1"):
        matterhorn.proven({"a.pdf": {"7.2-3": (0, 1)}})


def test_a_tagged_picture_needs_a_figure_and_a_link_its_words():
    file = File(pdf_judge_exam._doc("Fees", "<p>See the <a href='https://example.gov/f'>fee list</a>.</p>"))
    assert checks.link_places(file) == []
    assert checks.pictures(file) == []


def test_the_document_and_the_results_say_the_same():
    saved = json.loads(matterhorn.RESULTS.read_text(encoding="utf-8"))
    text = matterhorn.DOCUMENT.read_text(encoding="utf-8")
    assert [row["id"] for row in saved["criteria"]] == list(ASKED) == re.findall(r"^\| (\d\d-\d{3}) ", text, re.MULTILINE)
    assert "not a certification of PDF/UA" in text
    assert "creativecommons.org/licenses/by/4.0" in text


def test_the_step_uses_the_verapdf_that_ci_uses():
    pinned = r"verapdf/cli:v[\w.]+@sha256:\w+"
    step, samples = ((REPO / "e2e/a11y/tools" / name).read_text(encoding="utf-8") for name in ("wcag-step-pdf-85-matterhorn.sh", "make-pdf-samples.sh"))
    assert re.findall(pinned, step) == re.findall(pinned, samples)
