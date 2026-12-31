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

"""A release is held back until every WCAG result is a pass and is about the files being released."""

import json
import os
import re
import shutil
import subprocess

import pytest

import pdf_changed
import pdf_wcag_report
import wcag_gate as gate
import wcag_judges as judges
from tests.support.paths import REPO

PAGE, ANSWERS = "web/src/Page.tsx", "e2e/a11y/answers.json"


def git(root, *args):
    subprocess.run(["git", "-C", str(root), "-c", "user.name=T", "-c", "user.email=t@example.com", *args], check=True, capture_output=True)


def write(root, name, value):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value if isinstance(value, str) else json.dumps(value), encoding="utf-8")


def published(root, web="Passed", pdf="Passed", matterhorn="Passed"):
    row = {"id": "2.4.2", "title": "Page Titled", "note": ""}
    write(root, gate.PARTS["web"]["published"], {"criteria": [{**row, "result": web}]})
    write(root, gate.PARTS["pdf"]["published"], {
        "kinds": [{"id": "memo", "name": "Memos"}, {"id": "bill", "name": "Bills"}],
        "criteria": [{**row, "results": {"memo": "Does not apply", "bill": pdf}}],
    })
    write(root, gate.PARTS["matterhorn"]["published"], {
        "kinds": [{"id": "memo", "name": "Memos"}],
        "criteria": [{"id": "18-002", "title": "No subtype", "note": "", "results": {"memo": matterhorn}},
                     {"id": "23-001", "title": "None", "note": "", "results": {"memo": "No test"}}],
    })


@pytest.fixture
def released(tmp_path):
    """A small repository with a full run whose results are committed."""
    if not shutil.which("git"):
        pytest.skip("git is not installed")
    git(tmp_path, "init", "-q")
    write(tmp_path, PAGE, "one")
    write(tmp_path, ANSWERS, {"a": {"pass": True}})
    write(tmp_path, "e2e/a11y/criteria.json", [{"id": "2.4.2"}])
    write(tmp_path, "e2e/a11y/pdf_criteria.json", {"criteria": {"2.4.2": {}}})
    write(tmp_path, gate.PARTS["matterhorn"]["criteria"], {"criteria": {"18-002": {}, "23-001": {}}})
    published(tmp_path)
    commit(tmp_path)
    record(tmp_path)
    return tmp_path


def commit(root):
    git(root, "add", "-A")
    git(root, "commit", "-q", "--allow-empty", "-m", "change")


def record(root):
    for part in ("voiceover", "web", "pdf", "matterhorn"):
        gate.save_record(root, part, "2026-12-25")
    commit(root)


def problems(root, *parts):
    return "\n".join(gate.check(root, parts or ("web", "pdf")))


def test_a_full_run_that_passed_allows_the_release_even_after_its_results_are_committed(released):
    assert problems(released) == ""
    write(released, "docs/NOTES.md", "nothing under test")
    commit(released)
    assert problems(released) == ""


def test_uncommitted_changes_hold_the_release_back(released):
    write(released, "docs/NEW.md", "new")
    assert problems(released) == "There are uncommitted changes: docs/NEW.md"


def test_a_changed_page_makes_the_web_results_old_but_not_the_pdf_results(released):
    write(released, PAGE, "two")
    commit(released)
    assert problems(released, "pdf") == ""
    assert "The web results came from commit" in problems(released, "web")
    assert "The VoiceOver run on the web pages came from commit" in problems(released, "web")


def test_answers_changed_by_hand_after_the_run_do_not_count(released):
    write(released, ANSWERS, {"a": {"pass": True}, "b": {"pass": True}})
    commit(released)
    assert "were changed after the run" in problems(released, "web")


def test_without_a_full_run_nothing_may_be_released(released):
    (released / gate.RECORD).unlink()
    commit(released)
    found = problems(released)
    assert "[web] The web results have no record of a full run." in found
    assert "[pdf] The PDF results have no record of a full run." in found
    assert "[pdf] The Matterhorn results have no record of a full run." in found


@pytest.mark.parametrize(("results", "expected"), [
    ({"web": "Did not pass"}, "[web] 2.4.2 Page Titled: Did not pass."),
    ({"web": "Not tested"}, "[web] 2.4.2 Page Titled: Not tested."),
    ({"pdf": "Not tested"}, "[pdf] 2.4.2 Page Titled: Not tested for Bills."),
    ({"matterhorn": "Did not pass"}, "[matterhorn] 18-002 No subtype: Did not pass."),
])
def test_a_criterion_that_did_not_pass_is_listed(released, results, expected):
    published(released, **results)
    record(released)
    assert problems(released) == expected


def test_a_change_to_the_matterhorn_test_makes_only_its_results_old(released):
    write(released, "e2e/a11y/tools/matterhorn_checks.py", "changed")
    commit(released)
    assert problems(released, "pdf").startswith("[pdf] The Matterhorn results came from commit")
    assert "The PDF results" not in problems(released, "pdf")
    assert problems(released, "web") == ""


def test_a_criterion_without_a_result_is_listed(released):
    write(released, "e2e/a11y/criteria.json", [{"id": "2.4.2"}, {"id": "9.9.9"}])
    record(released)
    assert problems(released, "web") == "[web] 9.9.9: has no saved result"


def test_what_a_run_writes_does_not_make_that_run_old():
    for part, rule in gate.PARTS.items():
        for name in (*rule["evidence"], rule["published"], gate.RECORD):
            assert not any(gate.is_code(name.replace("*", "memo.txt"), each) for each in gate.PARTS), (part, name)


def test_every_step_says_what_it_does_and_needs():
    steps = sorted((REPO / "e2e/a11y/tools").glob("wcag-step-*.sh"))
    assert steps
    known = set(re.findall(r"^      (\w+)\) ", (REPO / "e2e/a11y/tools/wcag-run.sh").read_text(encoding="utf-8"), re.MULTILINE))
    for step in steps:
        text = step.read_text(encoding="utf-8")
        assert re.fullmatch(r"wcag-step-(web|pdf)-\d\d-[a-z-]+\.sh", step.name)
        assert os.access(step, os.X_OK)
        assert re.search(r"^# does: \S", text, re.MULTILINE), step.name
        assert set(re.search(r"^# needs:(.*)$", text, re.MULTILINE)[1].split()) <= known, step.name


# --- The judges

@pytest.mark.parametrize(("model", "name"), [
    ("claude-opus-5-6", "Claude Opus 5.6"), ("claude-fable-5", "Claude Fable 5"), ("claude-haiku-4-5-20251001", "Claude Haiku 4.5"),
])
def test_the_results_name_the_model_as_people_do(model, name):
    assert judges.display_name(model) == name


def test_a_short_name_for_a_model_is_refused():
    with pytest.raises(SystemExit, match="full id"):
        judges.display_name("opus")


def judge_with(tmp_path, monkeypatch, used="claude-opus-5-6", fails=False, no_ai=False):
    """Run one judge, played by a script that writes its answers and says which model it was."""
    (tmp_path / "bundle/batch1").mkdir(parents=True)
    (tmp_path / "bin").mkdir()
    said = json.dumps({"is_error": fails, "result": "it broke", "modelUsage": {used: {}}, "total_cost_usd": 1})
    (tmp_path / "bin/claude").write_text(f"#!/bin/sh\necho \"$CLAUDECODE$*\" > ../arguments\necho '{{\"doc01\": {{}}}}' > answers.json\necho '{said}'\n", encoding="utf-8")
    (tmp_path / "bin/claude").chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path / 'bin'}:{os.environ['PATH']}")
    monkeypatch.setenv("CLAUDECODE", "outer session")
    monkeypatch.delenv("WCAG_JUDGE_MODEL", raising=False)
    monkeypatch.delenv("WCAG_JUDGED_BY", raising=False)
    return judges.run(tmp_path / "bundle", no_ai)


def test_a_judge_is_fresh_shut_in_and_named(tmp_path, monkeypatch):
    assert judge_with(tmp_path, monkeypatch) == 0
    given = (tmp_path / "bundle/arguments").read_text(encoding="utf-8")
    assert "outer session" not in given
    assert {"--restricted", "--safe-mode", "--strict-mcp-config", "Read,Write,Edit,Glob"} <= set(given.split())
    assert judges.names(tmp_path / "bundle") == "Claude Opus 5.6"


@pytest.mark.parametrize("wrong", [{"used": "claude-haiku-5-5"}, {"fails": True}])
def test_answers_of_a_judge_that_failed_or_was_another_model_are_put_aside(tmp_path, monkeypatch, wrong):
    assert judge_with(tmp_path, monkeypatch, **wrong) == 1
    assert not (tmp_path / "bundle/batch1/answers.json").exists()


def test_without_ai_the_folders_wait_and_whoever_judges_is_named(tmp_path, monkeypatch, capsys):
    assert judge_with(tmp_path, monkeypatch, no_ai=True) == 4
    assert str(tmp_path / "bundle/batch1") in capsys.readouterr().out
    with pytest.raises(SystemExit, match="WCAG_JUDGED_BY"):
        judges.names(tmp_path / "bundle")


# --- Judging only the PDFs that changed

YES = {c: {"pass": True} for c in pdf_changed.WAYS["judge"]}
EXAM = [{"batch": "batch1", "criterion": "2.4.2", "faulty": 1, "missed": [], "good": 1, "good_refused": [], "counts": True}]


def saved_answers():
    return {
        "answers": {"m1": {"sample": "memo.pdf", "judge": YES, "voiceover": {}}, "old": {"sample": "bill.pdf", "judge": YES}},
        "rounds": {"judge": {"judge": "Claude Opus 5.6", "date": "2026-12-25", "exam": EXAM}},
    }


def test_only_samples_without_an_answer_for_every_criterion_need_a_judge():
    marks = {"memo.pdf": "m1", "bill.pdf": "new"}
    answers = saved_answers()["answers"]
    assert pdf_changed.lacking(marks, answers, "judge") == ["bill.pdf"]
    assert pdf_changed.lacking(marks, answers, "judge", again=("memo.pdf",)) == ["bill.pdf", "memo.pdf"]
    assert pdf_changed.lacking(marks, answers, "judge", fresh=True) == ["bill.pdf", "memo.pdf"]


def test_a_no_is_listed_until_the_sample_changes_or_the_failure_is_explained():
    no = {"m1": {"sample": "memo.pdf", "judge": {**YES, "2.4.2": {"pass": False, "why": "It says Untitled."}}}}
    assert pdf_changed.refused({"memo.pdf": "m1"}, no, "judge", set()) == ["memo.pdf 2.4.2: It says Untitled."]
    assert pdf_changed.refused({"memo.pdf": "m1"}, no, "judge", {"2.4.2"}) == []
    assert pdf_changed.refused({"memo.pdf": "changed"}, no, "judge", set()) == []


def test_a_new_round_adds_to_the_old_one_and_drops_samples_that_are_gone():
    found = {"answers": {"new": {"sample": "bill.pdf", "judge": YES}, "aside": {"sample": "x.pdf", "judge": YES}}, "exam": EXAM}
    merged = pdf_changed.merge(saved_answers(), found, "judge", "Claude Opus 6", "2027-01-02", {"m1", "new", "aside"}, {"new"})
    assert list(merged["answers"]) == ["new", "m1"]
    assert merged["rounds"]["judge"]["judge"] == "Claude Opus 5.6 and Claude Opus 6"
    assert [row["batch"] for row in merged["rounds"]["judge"]["exam"]] == ["batch1", "2027-01-02 batch1"]


def test_an_old_answer_does_not_stand_in_for_a_new_one_that_does_not_count():
    merged = pdf_changed.merge(saved_answers(), {"answers": {}, "exam": EXAM}, "judge", "Claude Opus 6", "2027-01-02", {"m1"}, {"m1"})
    assert "judge" not in merged["answers"].get("m1", {})
    assert merged["rounds"]["judge"]["judge"] == "Claude Opus 6"  # nothing of the earlier judge is left


def test_the_words_about_voiceover_name_every_version_that_was_used():
    before = "VoiceOver on macOS 26.6.2 (all 41 samples in Preview, and 12 of them in Safari and Chrome for Testing too)"
    assert pdf_changed.heard_with(before, "27.0", 42, 13) == (
        "VoiceOver on macOS 26.6.2 and 27.0 (all 42 samples in Preview, and 13 of them in Safari and Chrome for Testing too)")
    assert pdf_changed.heard_with(before, "26.6.2", 41, 12) == before


# --- The PDF results document

def test_the_pdf_document_counts_planted_faults_and_says_what_is_partly_tested():
    row = {"id": "2.4.2", "title": "Page Titled", "level": "A", "new_in_2_2": False, "note": "", "results": {"memo": "Passed", "bill": "Not tested"}}
    saved = {"version": "abc", "tested_at": "2026-12-25", "judge": "Claude Opus 5.6", "voiceover": "", "criteria": [row],
             "kinds": [{"id": "memo", "name": "Memos"}, {"id": "bill", "name": "Bills"}]}
    rule = {"id": "2.4.2", "needs": ["script", "judge"], "checks": ["title"]}
    missed = {**EXAM[0], "batch": "batch2", "missed": ["title-poor"], "counts": False}
    text = pdf_wcag_report.build(saved, [rule], {"judge": {"exam": [*EXAM, missed]}}, 2, "")
    assert "| 2.4.2 Page Titled | A | Partly tested | by script, by reading it (AI judge) | 2 of 3 | Not tested: Bills. |" in text


@pytest.mark.parametrize("name", ["e2e/pdf-keys/drive.py", "e2e/pdf-keys/viewers.py", "e2e/pdf-keys/planted.py"])
def test_a_change_to_the_keyboard_test_makes_the_pdf_results_old(released, name):
    write(released, name, "changed")
    commit(released)
    assert "The PDF results came from commit" in problems(released, "pdf")
    assert problems(released, "web") == ""
