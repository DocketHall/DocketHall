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
    rules.refuse_if_paid(bill, today)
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
    ("removed the call of refuse_if_paid()", "    None"),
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
    assert set(plant_bugs.tests_of(area)) == {f"tests/{p}" for p in (*tests, "platform/test_demo_restrictions.py")}
    assert all((plant_bugs.ROOT / p).exists() for p in plant_bugs.tests_of(area))


def test_the_report_counts_what_no_test_noticed_and_leaves_out_what_broke():
    bug = plant_bugs.bugs_in("a.py", b"x = a < b\n")[0]
    results = [plant_bugs.Result(bug, verdict, "why") for verdict in ("missed", "not run", "noticed", "broke")]
    text = plant_bugs.report("money", plant_bugs.Tests({}, []), results, planned=6)
    assert "2 of 3 bugs got past the tests" in text and "2 more could be tried" in text
    assert "a.py, line 1" in text and "a &lt; b" in text


WORKFLOW = yaml.safe_load((plant_bugs.ROOT / ".github/workflows/planted-bugs.yml").read_text(encoding="utf-8"))


def test_the_weekly_run_takes_every_area_and_no_file_is_in_two():
    matrix = WORKFLOW["jobs"]["plant"]["strategy"]["matrix"]["area"]
    assert json.loads(matrix[matrix.index("'") + 1 : matrix.rindex("'")]) == list(plant_bugs.AREAS)
    files = [f for area in plant_bugs.AREAS for f in plant_bugs.area_files(area)]
    assert sorted(files) == sorted(set(files))


def area_results(area, past=1, what="a < b", path="api/app/a.py"):
    bug = plant_bugs.Bug(path, 3, what, 0, 0, "", range(0))
    results = [plant_bugs.Result(bug, "missed")] * past + [plant_bugs.Result(bug, "noticed"), plant_bugs.Result(bug, "broke")]
    return plant_bugs.saved(area, 7, results, planned=len(results) + 2)


def test_the_issue_counts_each_area_and_names_those_that_did_not_finish(tmp_path):
    (tmp_path / "money.json").write_text(json.dumps(area_results("money", past=2)))
    said = plant_bugs.write_issue(tmp_path, tmp_path / "issue.md", 1, "https://run")
    body = (tmp_path / "issue.md").read_text(encoding="utf-8")
    assert said == "title=Planted bugs: week 7\nopen=true"
    assert ("Did not finish: sign-in, who sees what, deletion, records, permits, complaints, agendas, sales, licensing, citations, "
            "assistant, assistant actions.") in body and "(https://run)" in body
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
    assert listed > 300 and f"{len(areas) * 600 - listed} more are not listed here" in body


def test_only_the_report_job_may_write_issues_and_only_for_main():
    assert WORKFLOW["permissions"] == {"contents": "read"}
    assert "permissions" not in WORKFLOW["jobs"]["plant"]
    report = WORKFLOW["jobs"]["report"]
    assert report["permissions"] == {"contents": "read", "issues": "write"}
    assert report["needs"] == "plant"
    assert " ".join(report["if"].split()) == (
        "${{ !cancelled() && github.ref == 'refs/heads/main' && !inputs.areas "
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


# ------------------------------------------------------------------ a pull request

BEFORE = "def fee(a, b):\n    if a is None:\n        return 0\n    total = a + b\n    return total\n"


def repository(tmp_path, after, before=BEFORE):
    """A repository with one commit of ``before``, and ``after`` not yet committed."""
    def git(*arguments):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *arguments],
                       cwd=tmp_path, check=True, capture_output=True)
    app = tmp_path / "api/app"
    app.mkdir(parents=True)
    (app / "fees.py").write_text(before)
    git("init", "-q")
    git("add", ".")
    git("commit", "-qm", "before")
    (app / "fees.py").write_text(after)
    return tmp_path


def test_only_the_changed_lines_get_bugs(tmp_path):
    root = repository(tmp_path, BEFORE.replace("a + b", "a - b"))
    assert plant_bugs.changed_lines("HEAD", root) == {"api/app/fees.py": {4}}
    assert [b.what for b in plant_bugs.changed_bugs("HEAD", root).bugs] == ["changed “-” to “+” in a - b"]


def test_a_change_outside_the_app_gives_nothing_to_try(tmp_path):
    root = repository(tmp_path, BEFORE)
    (root / "other.py").write_text("x = 1 + 2\n")
    assert plant_bugs.changed_bugs("HEAD", root).bugs == []


@pytest.mark.parametrize("marked", [
    "    total = a - b  # harmless: the caller takes the size of it\n",
    "    # harmless: the caller takes the size of it\n    total = a - b\n",
])
def test_a_marked_bug_is_not_tried_and_its_reason_is_listed(tmp_path, marked):
    changes = plant_bugs.changed_bugs("HEAD", repository(tmp_path, BEFORE.replace("    total = a + b\n", marked)))
    assert changes.bugs == [] and [reason for _, reason in changes.harmless] == ["the caller takes the size of it"]
    said = plant_bugs.changes_report(changes, None, [])
    assert "Passed" in said and "the caller takes the size of it" in said


@pytest.mark.parametrize("mark", ["# harmless", "# harmless:", "# harmless:   "])
def test_a_mark_without_a_reason_does_not_count(tmp_path, mark):
    changes = plant_bugs.changed_bugs("HEAD", repository(tmp_path, BEFORE.replace("a + b", f"a - b  {mark}")))
    assert len(changes.bugs) == len(changes.unexplained) == 1 and changes.harmless == []


def test_a_mark_at_the_end_of_another_line_does_not_count(tmp_path):
    after = BEFORE.replace("return 0\n", "return 0  # harmless: about this line\n").replace("a + b", "a - b")
    assert len(plant_bugs.changed_bugs("HEAD", repository(tmp_path, after)).bugs) == 1


def test_a_query_over_several_lines_can_be_marked_above_its_statement(tmp_path):
    before = 'def f(conn):\n    pass\n'
    after = 'def f(conn):\n    # harmless: the table has one row\n    conn.execute(\n        """DELETE FROM a\n        WHERE city = %s"""\n    )\n'
    changes = plant_bugs.changed_bugs("HEAD", repository(tmp_path, after, before))
    assert changes.bugs == [] and len(changes.harmless) == 1


def a_bug():
    return plant_bugs.bugs_in("api/app/payments/late_fees.py", b"x = a < b\n")[0]


def test_tests_the_change_touches_are_tried_first_and_then_those_of_the_same_part():
    names = ["tests/rules/test_a.py::t", "tests/features/payments/test_b.py::t", "tests/platform/test_new.py::t"]
    tests = plant_bugs.Tests(dict(zip(names, (1.0, 2.0, 3.0), strict=True)), [],
                             {"api/app/payments/late_fees.py": {1: {f"{n}|run" for n in names}}},
                             rank=plant_bugs.closeness({"tests/platform/test_new.py"}))
    assert tests.for_bug(a_bug()) == [names[2], names[1], names[0]]


def test_tests_whose_fixtures_run_the_line_are_tried_after_those_that_run_it_themselves():
    contexts = {"slow|run", "quick|setup", "quicker|setup", "quicker|run", "gone|setup", "|"}
    tests = plant_bugs.Tests({"slow": 9.0, "quick": 1.0, "quicker": 0.5, "other": 0.1}, [], {"api/app/payments/late_fees.py": {1: contexts}})
    assert tests.for_bug(a_bug()) == ["quicker", "slow", "quick"]


def test_a_test_too_slow_to_try_does_not_keep_out_quicker_ones_after_it():
    tests = plant_bugs.Tests({"a": 30.0, "slow": 80.0, "b": 50.0, "c": 20.0, "d": 10.0}, [], most_seconds=90)
    assert tests.that_fit(["a", "slow", "b", "c", "d"]) == ["a", "b", "d"]
    assert tests.that_fit(["slow", "a", "d"]) == ["slow", "d"]
    assert plant_bugs.Tests({"slow": 200.0, "a": 1.0}, []).that_fit(["slow", "a"]) == ["slow"]


def test_the_test_that_happened_to_start_the_app_is_not_one_that_runs_its_code():
    source = "import x\nasync def lifespan(app):\n    start()\n    yield\n"
    path = "api/app/payments/late_fees.py"
    by_line = {"api/app/main.py": {1: {""}, 3: {"first|setup"}, 4: {"first|setup"}},
               path: {1: {"first|setup"}, 2: {"first|setup", "second|setup", "first|run"}}}
    plant_bugs.forget_who_started_the_app(by_line, source)
    assert by_line[path] == {1: {""}, 2: {"", "second|setup", "first|run"}}
    tests = plant_bugs.Tests({"first": 1.0, "second": 1.0, "third": 1.0}, [], by_line)
    assert tests.for_bug(a_bug()) == ["first", "second", "third"]  # ran only as the app started: any test may notice
    plant_bugs.forget_who_started_the_app({}, (plant_bugs.ROOT / plant_bugs.STARTS_THE_APP[0]).read_text(encoding="utf-8"))


def test_the_tests_of_each_share_are_put_together(tmp_path):
    for number in (1, 2):
        share = plant_bugs.Tests({f"t{number}": 1.0}, [f"f{number}"], {"a.py": {3: {f"t{number}|run"}}, "b.py": {1: {"x|run"}}})
        plant_bugs.save_measured(share, {"a.py"}, tmp_path / f"{number}.json")
    tests = plant_bugs.load_measured(tmp_path)
    assert tests.by_line == {"a.py": {3: {"t1|run", "t2|run"}}}
    assert tests.seconds == {"t1": 1.0, "t2": 1.0} and tests.failing == ["f1", "f2"]


def test_a_program_in_its_own_process_is_tried_with_the_tests_that_start_it(tmp_path):
    worker, starter = next(iter(plant_bugs.STARTED_BY.items()))
    bug = plant_bugs.bugs_in(worker, b"x = a < b\n")[0]
    share = plant_bugs.Tests({"t1": 1.0, "t2": 1.0}, ["t3"], {starter: {1: {""}, 7: {"t1|run", "t3|run"}}, "api/app/other.py": {1: {"t2|run"}}})
    plant_bugs.save_measured(share, {worker}, tmp_path / "1.json")
    tests = plant_bugs.load_measured(tmp_path)
    assert tests.for_bug(bug) == ["t1"] and set(tests.by_line) == {starter}
    assert plant_bugs.settle(plant_bugs.Result(bug, "missed"), tests).verdict == plant_bugs.UNSETTLED
    for file in (*plant_bugs.STARTED_BY, *plant_bugs.STARTED_BY.values()):
        assert (plant_bugs.ROOT / file).exists()


def test_a_bug_is_not_settled_when_a_test_that_might_notice_was_not_tried():
    bug = a_bug()
    broken = plant_bugs.Tests({}, ["t"], {bug.path: {1: {"t|run"}}})
    fine = plant_bugs.Tests({}, [])
    missed = plant_bugs.Result(bug, "missed")
    assert plant_bugs.settle(missed, fine).verdict == "missed"
    assert plant_bugs.settle(missed, broken).verdict == plant_bugs.UNSETTLED
    assert plant_bugs.settle(plant_bugs.Result(bug, "not run"), broken).verdict == plant_bugs.UNSETTLED
    assert plant_bugs.settle(plant_bugs.Result(bug, "missed", left_out=2), fine).verdict == plant_bugs.UNSETTLED
    assert plant_bugs.settle(plant_bugs.Result(bug, "noticed"), broken).verdict == "noticed"


def test_the_summary_of_a_change_says_what_got_past_what_was_not_tried_and_what_fails_already():
    tried, untried = a_bug(), plant_bugs.bugs_in("api/app/z.py", b"y = c > d\n")[0]
    changes = plant_bugs.Changes([tried, untried])
    said = plant_bugs.changes_report(changes, plant_bugs.Tests({}, ["tests/x.py::t"]), [plant_bugs.Result(tried, "not run")])
    assert "Failed. 1 of 2" in said and "No test runs the line" in said and "Not tried: 1" in said
    assert "api/app/z.py, line 1" in said and "tests fail without any bug" in said and "tests/x.py::t" in said
    elsewhere = plant_bugs.changes_report(changes, plant_bugs.Tests({}, []), [plant_bugs.Result(tried, "noticed"), plant_bugs.Result(untried, "missed")])
    assert "Passed. 1 of 2" in elsewhere and "No test noticed" in elsewhere and "fails the check: 0." in elsewhere
    passed = plant_bugs.changes_report(changes, plant_bugs.Tests({}, []), [plant_bugs.Result(tried, "broke")])
    assert "Passed. No bug got past" in passed and "Broke the app: 1" in passed


@pytest.mark.parametrize(("path", "stops"), [
    ("api/app/payments/late_fees.py", True), ("api/app/values/money.py", True), ("api/app/sign_in/sso.py", True), ("api/app/storage/routes.py", True),
    ("api/app/modules/agendas/queries.py", False), ("api/app/payments_report.py", False),
])
def test_any_bug_stops_a_merge_only_in_money_sign_in_and_who_sees_what(monkeypatch, capsys, path, stops):
    bug = plant_bugs.bugs_in(path, b"x = a < b\n")[0]
    monkeypatch.setattr(plant_bugs, "run", lambda bugs, *_: (plant_bugs.Tests({}, []), [plant_bugs.Result(bug, "missed")]))
    assert plant_bugs._try_changes(plant_bugs.Changes([bug]), "HEAD", None, 1, 1) == (1 if stops else 0)
    assert f"::{'error' if stops else 'warning'} file={path}" in capsys.readouterr().out


def dropped(condition, path="api/app/modules/agendas/queries.py"):
    """The bug that drops this condition from a query."""
    (bug,) = plant_bugs.bugs_in(path, f'q = "DELETE FROM a WHERE {condition}"\n'.encode())
    assert bug.what == f"dropped the condition “{condition}” from the query"
    return bug


@pytest.mark.parametrize(("condition", "stops"), [
    ("id = %s", True), ("i.agenda_id = %s", True), ("token_hash = %s", True), ("permit_id = %(permit)s", True),
    ("status = %s", False), ("a.agenda_id = b.id", False), ("item_id IS NULL", False), ("paid = %s", False),
])
def test_a_query_that_loses_the_one_record_it_was_given_stops_a_merge_everywhere(monkeypatch, capsys, condition, stops):
    bug = dropped(condition)
    monkeypatch.setattr(plant_bugs, "run", lambda *_: (plant_bugs.Tests({}, []), [plant_bugs.Result(bug, "missed")]))
    assert plant_bugs._try_changes(plant_bugs.Changes([bug]), "HEAD", None, 1, 1) == (1 if stops else 0)
    said = capsys.readouterr().out
    assert f"::{'error' if stops else 'warning'} file={bug.path}" in said and f"which fails the check: {int(stops)}." in said


def test_running_out_of_time_stops_a_merge_only_where_a_bug_would(monkeypatch, capsys):
    money, elsewhere = (plant_bugs.bugs_in(f"api/app/{p}.py", b"x = a < b\n")[0] for p in ("payments/late_fees", "modules/agendas/queries"))
    monkeypatch.setattr(plant_bugs, "run", lambda *_: (plant_bugs.Tests({}, []), []))
    assert plant_bugs._try_changes(plant_bugs.Changes([elsewhere]), "HEAD", None, 1, 1) == 0
    assert "which does not fail the check" in capsys.readouterr().out
    assert plant_bugs._try_changes(plant_bugs.Changes([money, elsewhere]), "HEAD", None, 1, 1) == 1
    said = capsys.readouterr().out
    assert "Failed. No bug got past" in said and "::error title=Planted bugs not tried::Time ran out before 1 in code" in said


def test_bugs_that_can_stop_the_merge_come_first_and_each_is_in_one_share(tmp_path, monkeypatch):
    paths = [f"api/app/{p}.py" for p in ("modules/agendas/a", "modules/agendas/b", "payments/late_fees")]
    for path in paths:
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text("x = a < b\n")
    monkeypatch.setattr(plant_bugs, "changed_lines", lambda *_: {path: {1} for path in paths})
    changes = plant_bugs.changed_bugs("main", tmp_path)
    assert changes.bugs[0].path == paths[2]
    shares = [plant_bugs.share_of(changes, f"{n}/2").bugs for n in (1, 2)]
    assert sorted(b.key for share in shares for b in share) == sorted(b.key for b in changes.bugs)
    assert all(shares)


def test_a_query_that_loses_its_record_is_tried_before_what_cannot_stop_the_merge(tmp_path, monkeypatch):
    path = "api/app/modules/agendas/queries.py"
    (tmp_path / path).parent.mkdir(parents=True)
    (tmp_path / path).write_text("\n".join(["x = a < b"] * 9 + ['q = "DELETE FROM a WHERE id = %s"']) + "\n")
    monkeypatch.setattr(plant_bugs, "changed_lines", lambda *_: {path: set(range(1, 11))})
    bugs = plant_bugs.changed_bugs("main", tmp_path).bugs
    assert [plant_bugs.blocks(bug) for bug in bugs] == [True] + [False] * 9


CHANGES = yaml.safe_load((plant_bugs.ROOT / ".github/workflows/planted-bugs-on-changes.yml").read_text(encoding="utf-8"))


@pytest.mark.parametrize(("bugs", "results", "passes"), [
    ("0", "success skipped skipped", True), ("3", "success success success", True), ("3", "success success failure", False),
    ("3", "success failure skipped", False), ("", "failure skipped skipped", False), ("3", "success skipped skipped", False),
])
def test_the_one_result_of_a_pull_request(bugs, results, passes):
    assert CHANGES["permissions"] == {"contents": "read"}
    assert all("permissions" not in job for job in CHANGES["jobs"].values())
    step = CHANGES["jobs"]["result"]["steps"][0]
    done = subprocess.run(["bash", "-eo", "pipefail", "-c", step["run"]], env={"BUGS": bugs, "RESULTS": results}, capture_output=True)
    assert (done.returncode == 0) is passes


@pytest.mark.parametrize(("bugs", "blocking", "only_report", "planted", "left"), [
    ("5", "0", "false", "0", "5"), ("5", "0", "true", "5", "0"), ("5", "2", "false", "5", "0"), ("0", "0", "false", "0", "0"),
])
def test_bugs_that_cannot_stop_a_merge_are_left_for_the_report(tmp_path, bugs, blocking, only_report, planted, left):
    (step,) = [s for s in CHANGES["jobs"]["find"]["steps"] if s.get("id") == "now"]
    output = tmp_path / "output"
    given = {"BUGS": bugs, "BLOCKING": blocking, "ONLY_REPORT": only_report, "GITHUB_OUTPUT": str(output)}
    subprocess.run(["bash", "-eo", "pipefail", "-c", step["run"]], env=given, check=True)
    assert output.read_text().splitlines() == [f"bugs={planted}", f"left-to-report={left}"]


CI = yaml.safe_load((plant_bugs.ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8"))


def test_bugs_are_planted_only_once_the_tests_have_passed():
    planted = CI["jobs"]["planted-bugs"]
    assert set(planted["needs"]) == {"backend-and-static-tests", "frontend-tests-and-build", "playwright-e2e"}
    assert "always()" not in planted["if"] and "cancelled()" not in planted["if"]  # either would run it after a failure
    assert list(CHANGES[True]) == ["workflow_call"]  # YAML reads the word "on" as true
    assert "concurrency" not in CHANGES  # it would be the group of ci.yml, which would cancel itself


@pytest.mark.parametrize(("result", "passes"), [("success", True), ("failure", False), ("skipped", False), ("cancelled", False)])
def test_the_required_check_fails_when_the_bugs_were_not_planted(result, passes):
    required = CI["jobs"]["planted-bugs-in-changes"]
    assert required["needs"] == "planted-bugs" and "!cancelled()" in required["if"]
    done = subprocess.run(["bash", "-eo", "pipefail", "-c", required["steps"][0]["run"]], env={"RESULT": result}, capture_output=True)
    assert (done.returncode == 0) is passes


def test_no_required_check_waits_for_the_report():
    report = CI["jobs"]["planted-bugs-report"]
    assert report["needs"] == "planted-bugs" and report["with"] == {"only-report": True}
    assert not [name for name, job in CI["jobs"].items() if "planted-bugs-report" in str(job.get("needs", ""))]


def test_of_the_changed_tests_those_named_for_the_same_part_come_first():
    rank = plant_bugs.closeness({"tests/features/payments/test_a.py", "tests/platform/test_b.py"})
    files = ["features/payments/test_a.py", "platform/test_b.py", "features/payments/test_c.py", "platform/test_d.py"]
    assert [rank(a_bug(), f"tests/{file}::test_x") for file in files] == [0, 1, 2, 3]


def with_constants(root):
    """An app in which one function uses a constant directly and another through a constant made from it. Gives a bug in the first."""
    files = {
        "parts.py": "IS_OPEN = 1 < 2\n_OWN = 1 < 3\n\ndef own():\n    return _OWN\n",
        "lists.py": "from .parts import IS_OPEN\nOVERDUE = (IS_OPEN,\n           2)\n\ndef direct():\n    if True:\n        return IS_OPEN\n",
        "fees.py": "from . import lists\n\ndef indirect():\n    return lists.OVERDUE\n\ndef other():\n    _OWN = 3\n    return _OWN\n",
    }
    (root / "api/app").mkdir(parents=True)
    for name, source in files.items():
        (root / "api/app" / name).write_text(source, encoding="utf-8")
    return plant_bugs.bugs_in("api/app/parts.py", files["parts.py"].encode())


def test_a_constant_is_followed_to_the_lines_that_use_it(tmp_path):
    is_open, own = with_constants(tmp_path)
    assert plant_bugs.uses_of(is_open, tmp_path) == {"api/app/lists.py": {7}, "api/app/fees.py": {4}}
    assert plant_bugs.uses_of(own, tmp_path) == {"api/app/parts.py": {5}}  # a private name means something only in its own file


def test_a_bug_in_a_constant_is_tried_with_the_tests_that_use_it(tmp_path, monkeypatch):
    bug, _ = with_constants(tmp_path)
    uses = plant_bugs.uses_of(bug, tmp_path)
    monkeypatch.setattr(plant_bugs, "uses_of", lambda _: uses)
    ran = {"api/app/parts.py": {1: {"", "first_to_import|run"}}, "api/app/lists.py": {7: {"a|run"}}, "api/app/fees.py": {4: {"b|run", "c|setup"}}}
    tests = plant_bugs.Tests({"first_to_import": 0.1, "a": 1.0, "b": 2.0, "c": 0.5, "unrelated": 0.1}, [], ran)
    assert tests.for_bug(bug) == ["a", "b", "c"]
    nobody = plant_bugs.Tests({"unrelated": 0.1}, [], {"api/app/parts.py": {1: {""}}})
    assert nobody.for_bug(bug) == ["unrelated"]  # no test runs a use: any may notice
