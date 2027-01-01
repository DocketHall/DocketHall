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


"""The WCAG check runs on the pull requests that can change a page, and its result is always reported."""

import os
import shutil
import subprocess

import pytest
import yaml

from tests.support.paths import REPO

JOBS = yaml.safe_load((REPO / ".github/workflows/ci.yml").read_text(encoding="utf-8"))["jobs"]
needs_git = pytest.mark.skipif(not shutil.which("git"), reason="Requires git")


def run(step: dict, **options) -> subprocess.CompletedProcess:
    return subprocess.run(["bash", "-e", "-c", step["run"]], capture_output=True, text=True, **options)


def step(job: str, **wanted: str) -> dict:
    (found,) = [s for s in JOBS[job]["steps"] if wanted.items() <= s.items()]
    return found


def git(repo, *args: str) -> None:
    subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.org", "-c", "commit.gpgsign=false", *args], cwd=repo, check=True, capture_output=True)


def write(repo, name: str, text: str) -> None:
    (repo / name).parent.mkdir(parents=True, exist_ok=True)
    (repo / name).write_text(text, encoding="utf-8")


@pytest.fixture
def repo(tmp_path):
    """A branch to change, and a base branch that moved on in the meantime: its own change of a page must not count."""
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    write(root, "web/src/old.tsx", "a page of several words\n" * 9)
    write(root, "web/src/stays.tsx", "so that git does not take the folder for moved")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "start")
    git(root, "checkout", "-q", "-b", "change")
    git(root, "checkout", "-q", "main")
    write(root, "web/src/other.tsx", "merged by another pull request")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "another")
    git(root, "checkout", "-q", "change")
    return root


def needed(repo, tmp_path) -> str:
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "change")
    git(repo, "checkout", "-q", "main")
    git(repo, "merge", "-q", "--no-ff", "--no-edit", "change")  # what GitHub checks out for a pull request
    output = tmp_path / "output"
    done = run(step("wcag-needed", id="compare"), cwd=repo, env={"PATH": os.environ["PATH"], "GITHUB_OUTPUT": str(output)})
    assert done.returncode == 0, done.stderr
    return output.read_text(encoding="utf-8").strip()


@needs_git
@pytest.mark.parametrize(("changed", "answer"), [
    ("web/src/new.tsx", "true"),
    ("web/src/caf\u00e9.tsx", "true"),
    ("api/app/main.py", "true"),
    ("e2e/a11y/states.js", "true"),
    (".github/workflows/ci.yml", "true"),
    (".github/actions/start-site/action.yml", "true"),
    ("docs/RELEASE_PROCESS.md", "false"),
    ("docs/web/notes.md", "false"),
    ("tests/rules/test_words.py", "false"),
    (".github/workflows/release.yml", "false"),
])
def test_the_check_is_needed_when_a_page_or_its_test_can_change(repo, tmp_path, changed, answer):
    write(repo, changed, "new")
    assert needed(repo, tmp_path) == f"needed={answer}"


@needs_git
def test_moving_a_page_away_counts_as_a_change(repo, tmp_path):
    (repo / "docs").mkdir()
    git(repo, "mv", "web/src/old.tsx", "docs/old.tsx")
    assert needed(repo, tmp_path) == "needed=true"


@needs_git
def test_a_comparison_that_fails_does_not_count_as_no_change(tmp_path):
    git(tmp_path, "init", "-q")
    output = tmp_path / "output"
    done = run(step("wcag-needed", id="compare"), cwd=tmp_path, env={"PATH": os.environ["PATH"], "GITHUB_OUTPUT": str(output)})
    assert done.returncode != 0
    assert not output.exists()


@pytest.mark.parametrize(("needed", "compared", "checked", "passes"), [
    ("true", "success", "success", True),
    ("false", "success", "skipped", True),
    ("true", "success", "failure", False),
    ("true", "success", "cancelled", False),
    ("true", "success", "skipped", False),
    ("", "failure", "skipped", False),
    ("", "cancelled", "skipped", False),
    ("", "success", "skipped", False),
])
def test_the_required_check_passes_only_when_the_pages_passed_or_did_not_change(needed, compared, checked, passes):
    (only,) = JOBS["wcag-on-changes"]["steps"]
    done = run(only, env={"NEEDED": needed, "RESULTS": f"{compared} {checked}"})
    assert (done.returncode == 0) is passes


def test_the_required_check_always_reports_on_a_pull_request():
    required = JOBS["wcag-on-changes"]
    assert required["needs"] == ["wcag-needed", "wcag"]
    assert required["if"] == "${{ !cancelled() && github.event_name == 'pull_request' }}"


def test_nothing_else_waits_for_the_check():
    waiting = {name for name, job in JOBS.items() if {"wcag", "wcag-needed"} & set([job["needs"]] if isinstance(job.get("needs"), str) else job.get("needs", []))}
    assert waiting == {"wcag", "wcag-on-changes"}


def test_main_and_pull_requests_run_the_same_check_on_the_same_site():
    checks = [step(job, id="wcag") for job in ("wcag", "playwright-e2e")]
    assert checks[0]["run"] == checks[1]["run"] and checks[0]["env"] == checks[1]["env"]
    assert all(step(job, uses="./.github/actions/start-site") for job in ("wcag", "playwright-e2e"))
    names = [s.get("name") for s in JOBS["playwright-e2e"]["steps"]]
    assert names.index("Check every page against WCAG") < names.index("Run the other browser tests")
