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
"""A program that reads a file somebody sent is stopped when it takes too long or answers with too much."""

import subprocess
import sys
import time

import pytest

from app.processes.child_process import TooMuchOutput, run_limited


def run(code, data=b"", *, seconds=30, most_bytes=100, args=()):
    return run_limited([sys.executable, "-c", code, *args], data, seconds=seconds, most_bytes=most_bytes, env={"ONLY": "this"})


def test_the_program_gets_its_input_and_its_answer_comes_back():
    done = run("import os, sys; sys.stdout.write(f'{len(sys.stdin.read())} {os.environ[\"ONLY\"]}'); sys.exit(3)", b"x" * 1_000_000)
    assert (done.stdout, done.returncode) == (b"1000000 this", 3)


def test_a_program_that_does_not_read_its_input_still_answers():
    assert run("print('done')", b"x" * 1_000_000).stdout.strip() == b"done"


def test_an_answer_may_be_as_long_as_the_limit_and_no_longer():
    assert len(run("print('x' * 100, end='')").stdout) == 100
    with pytest.raises(TooMuchOutput):
        run("print('x' * 101, end='')")


@pytest.mark.parametrize(("code", "error"), [
    ("while True: print('x' * 1000)", TooMuchOutput),
    ("import time; time.sleep(60)", subprocess.TimeoutExpired),
    ("import subprocess, sys; subprocess.run([sys.executable, '-c', 'import time; time.sleep(60)'])", subprocess.TimeoutExpired),
], ids=["endless-answer", "slow", "slow-program-of-its-own"])
def test_it_is_stopped_with_what_it_started(code, error):
    started = time.monotonic()
    with pytest.raises(error):
        run(code, seconds=2)
    assert time.monotonic() - started < 30


def test_only_the_end_of_a_long_log_is_kept():
    log = run("import sys; sys.stderr.write('x' * 1_000_000 + 'the end')").stderr
    assert log.endswith(b"the end") and len(log) == 4000


def test_it_gives_way_to_the_web_server():
    import os

    ours = os.nice(0)
    assert int(run("import os, sys; sys.stdin.read(); print(os.nice(0))").stdout) == max(ours, 10)


@pytest.mark.skipif(sys.platform != "linux", reason="only Linux has this setting")
def test_it_is_stopped_first_when_memory_runs_out():
    assert run("import sys; sys.stdin.read(); print(open('/proc/self/oom_score_adj').read())").stdout.strip() == b"1000"
