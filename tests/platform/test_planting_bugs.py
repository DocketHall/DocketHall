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

import plant_bugs
import pytest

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
