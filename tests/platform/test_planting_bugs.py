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


"""The bugs that scripts/plant_bugs.py makes for its weekly run."""

import ast
import json
import os
import subprocess

import plant_bugs
import pytest
import yaml

SOURCE = '''
"""Says WHERE a = 1 AND b = 2, but is no query."""
LIMIT_DAYS = 30


def late(bill, conn, today):
    """UPDATE nothing SET nothing."""
    if bill.paid is None:
        raise ValueError("é")
    fee = bill.due + bill.fee
    logger.info("late %s", fee > 1)
    conn.execute(
        "DELETE FROM bills b WHERE b.city = %s AND b.due_date < %s "
        f"AND b.kind IN ('a', 'b') AND {today} > 1 AND seen_at < now() RETURNING id",
        (1, 2),
    )
    return bill.due <= today and fee not in (1, 2)
'''


def planted(source=SOURCE):
    raw = source.encode()
    return {bug.what: bug.applied(raw).decode() for bug in plant_bugs.bugs_in("a.py", raw)}


@pytest.mark.parametrize(("what", "text"), [
    ("skipped the refusal when bill.paid is None", "if False:"),
    ("changed “is” to “is not” in bill.paid is None", "if bill.paid is not None:"),
    ("changed “+” to “-” in bill.due + bill.fee", "bill.due - bill.fee"),
    ("changed “<=” to “<” in bill.due <= today", "return bill.due < today"),
    ("changed “not in” to “in” in fee not in (1, 2)", "fee in (1, 2)"),
    ("changed “and” to “or” in bill.due <= today and fee not in (1, 2)", "today or fee"),
    ("doubled LIMIT_DAYS, which is 30", "LIMIT_DAYS = (30 * 2 + 1)"),
    ("dropped the condition “b.city = %s” from the query", "WHERE (b.city = %s OR TRUE) AND b.due_date"),
    ("dropped the condition “b.kind IN ('a', 'b')” from the query", "AND (b.kind IN ('a', 'b') OR TRUE) AND {today}"),
    ("dropped the condition “seen_at < now()” from the query", "(seen_at < now() OR TRUE) RETURNING"),
])
def test_a_bug_changes_what_it_says(what, text):
    changed = planted()[what]
    ast.parse(changed)
    assert text in changed
    differing = [new for old, new in zip(SOURCE.splitlines(), changed.splitlines(), strict=True) if old != new]
    assert len(differing) == 1 and text.splitlines()[0] in differing[0]


def test_text_logging_and_the_present_moment_get_no_bugs():
    whats = "\n".join(planted())
    assert "a = 1" not in whats and "fee > 1" not in whats and "nothing" not in whats and "to “<=” in the query “… now()" not in whats
    assert sum("in the query" in w for w in planted()) == 2  # due_date < %s, and {today} > 1


def test_every_bug_comes_up_once_in_a_cycle_and_files_take_turns():
    files = plant_bugs.area_files("deletion")
    bugs = [bug for f in files for bug in plant_bugs.bugs_in(f, (plant_bugs.ROOT / f).read_bytes())]
    assert len({bug.key for bug in bugs}) == len(bugs) > 100
    weeks = [plant_bugs.choose(bugs, week) for week in range(plant_bugs.WEEKS_IN_CYCLE)]
    assert sorted(b.key for week in weeks for b in week) == sorted(b.key for b in bugs)
    assert plant_bugs.choose(bugs, 1) == weeks[1] != plant_bugs.choose(bugs, 1 + plant_bugs.WEEKS_IN_CYCLE)
    for week in weeks:
        first = [b.path for b in week[: len({b.path for b in week})]]
        assert len(set(first)) == len(first)


@pytest.mark.parametrize("area", plant_bugs.AREAS)
def test_the_files_and_tests_of_each_area_exist(area):
    code, tests = plant_bugs.AREAS[area]
    assert [p for p in code if not (plant_bugs.ROOT / "api/app" / p).exists()] == []
    assert [p for p in tests if not (plant_bugs.ROOT / "tests" / p).exists()] == []


def test_the_report_counts_what_no_test_noticed_and_leaves_out_what_broke():
    bug = plant_bugs.bugs_in("a.py", b"x = a < b\n")[0]
    results = [plant_bugs.Result(bug, verdict, "why") for verdict in ("missed", "not run", "noticed", "broke")]
    text = plant_bugs.report("money", plant_bugs.Tests({}, []), results, planned=6)
    assert "2 of 3 bugs got past the tests" in text and "2 more could be tried" in text
    assert "a.py, line 1" in text and "a &lt; b" in text


WORKFLOW = yaml.safe_load((plant_bugs.ROOT / ".github/workflows/planted-bugs.yml").read_text(encoding="utf-8"))


def area_results(area, past=1, what="a < b", path="api/app/a.py"):
    bug = plant_bugs.Bug(path, 3, what, 0, 0, "", range(0))
    results = [plant_bugs.Result(bug, "missed")] * past + [plant_bugs.Result(bug, "noticed"), plant_bugs.Result(bug, "broke")]
    return plant_bugs.saved(area, 7, results, planned=len(results) + 2)


def test_the_issue_counts_each_area_and_names_those_that_did_not_finish(tmp_path):
    (tmp_path / "money.json").write_text(json.dumps(area_results("money", past=2)))
    said = plant_bugs.write_issue(tmp_path, tmp_path / "issue.md", 1, "https://run")
    body = (tmp_path / "issue.md").read_text(encoding="utf-8")
    assert said == "title=Planted bugs: week 7\nopen=true"
    assert "Did not finish: sign-in, who sees what, deletion." in body and "(https://run)" in body
    assert "- money: 2 of 3 got past. Time ran out before 2 more could be tried." in body
    assert body.count("- `api/app/a.py`, line 3: `a < b`") == 2


def test_no_issue_is_opened_when_every_area_finished_and_nothing_got_past(tmp_path):
    for area in plant_bugs.AREAS:
        (tmp_path / f"{area}.json").write_text(json.dumps(area_results(area, past=0)))
    assert plant_bugs.write_issue(tmp_path, tmp_path / "issue.md", 1, "u").endswith("open=false")
    assert "Did not finish" not in (tmp_path / "issue.md").read_text(encoding="utf-8")


def test_a_run_where_no_area_finished_still_opens_an_issue(tmp_path):
    assert plant_bugs.write_issue(tmp_path / "none", tmp_path / "issue.md", 9, "u") == "title=Planted bugs: week 9\nopen=true"


@pytest.mark.parametrize(("text", "span"), [
    ("x == '@someone <b>'", "`x == '@someone <b>'`"),
    ("a ` b", "``a ` b``"),
    ("`` @team", "``` `` @team ```"),
    ("one\n\n### two", "`one ### two`"),
])
def test_text_from_the_code_cannot_mention_anyone_or_break_the_issue(text, span):
    body = plant_bugs.issue_body({"money": area_results("money", what=text)}, "u")
    assert f"line 3: {span}\n" in body


def test_a_long_list_is_cut_to_fit_and_says_how_much_is_left_out():
    areas = {area: area_results(area, past=600, what="a" * 100) for area in plant_bugs.AREAS}
    body = plant_bugs.issue_body(areas, "u")
    assert len(body) <= plant_bugs.MOST_ISSUE_CHARACTERS < 65_536
    listed = body.count("- `api/app/a.py`")
    assert listed > 300 and f"{2400 - listed} more are not listed here" in body


def test_only_the_report_job_may_write_issues_and_only_for_main():
    assert WORKFLOW["permissions"] == {"contents": "read"}
    assert "permissions" not in WORKFLOW["jobs"]["plant"]
    report = WORKFLOW["jobs"]["report"]
    assert report["permissions"] == {"contents": "read", "issues": "write"}
    assert report["needs"] == "plant"
    assert " ".join(report["if"].split()) == (
        "${{ !cancelled() && github.ref == 'refs/heads/main' "
        "&& (github.event_name == 'schedule' || github.event_name == 'workflow_dispatch') }}")


@pytest.mark.parametrize(("issue", "worth_opening", "did"), [
    ("", "true", "issue create"), ("7", "true", "issue edit"), ("7", "false", "issue edit"), ("", "false", ""),
])
def test_one_issue_per_week_is_opened_or_updated(tmp_path, issue, worth_opening, did):
    gh = tmp_path / "gh"
    gh.write_text(f'#!/bin/sh\necho "$1 $2" >> "{tmp_path}/calls"\n[ "$2" != list ] || printf "%s" "{issue}"\n')
    gh.chmod(0o755)
    step = next(s for s in WORKFLOW["jobs"]["report"]["steps"] if s.get("name") == "Open or update this week's issue")
    subprocess.run(["bash", "-eo", "pipefail", "-c", step["run"]], check=True, cwd=tmp_path,
                   env={"PATH": f"{tmp_path}:{os.environ['PATH']}", "TITLE": "t", "OPEN": worth_opening})
    assert (tmp_path / "calls").read_text().replace("issue list\n", "").strip() == did
