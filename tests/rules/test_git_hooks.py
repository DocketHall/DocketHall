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


"""What the hook that runs before a push tests, and when it lets the push go on. Docker is a stub, and so is Python."""

from __future__ import annotations

import os
import shutil
import subprocess
import tarfile
from pathlib import Path

import pytest

from tests.support.paths import REPO

NONE = "0" * 40
ROUTES = "api/app/routes.py"

pytestmark = pytest.mark.skipif(not shutil.which("git"), reason="Requires git")


class Project:
    def __init__(self, folder: Path):
        self.root = folder / "project"
        self.bin = folder / "bin"
        self.tested = folder / "tested.tar"
        self.root.mkdir()
        self.bin.mkdir()
        # A hook's environment names the repository it is for, which would lead git here to this one.
        self.env = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
        self.env["PATH"] = f"{self.bin}:{os.environ['PATH']}"
        self.stub("python3", "exit 1")
        self.docker(tests_pass=True)
        self.git("init", "-q", "-b", "main")
        self.main = self.commit("tests/rules/test_routes.py", "")
        self.git("update-ref", "refs/remotes/origin/main", self.main)

    def stub(self, name: str, body: str) -> None:
        (self.bin / name).write_text(f"#!/usr/bin/env bash\n{body}\n", encoding="utf-8")
        (self.bin / name).chmod(0o755)

    def docker(self, tests_pass: bool) -> None:
        self.stub("docker", f'if [ "$1" = run ]; then cat > "{self.tested}"; echo "a rule is broken"; exit {int(not tests_pass)}; fi')

    def git(self, *args: str) -> str:
        who = ("-c", "user.name=T", "-c", "user.email=t@example.com")
        return subprocess.run(
            ["git", *who, *args], cwd=self.root, env=self.env, check=True, capture_output=True, text=True,
        ).stdout.strip()

    def write(self, name: str, text: str) -> None:
        (self.root / name).parent.mkdir(parents=True, exist_ok=True)
        (self.root / name).write_text(text, encoding="utf-8")

    def commit(self, name: str, text: str) -> str:
        self.write(name, text)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "Change")
        return self.git("rev-parse", "HEAD")

    def push(self, commit: str, there_now: str = NONE, to: str = "refs/heads/work") -> subprocess.CompletedProcess:
        return subprocess.run(
            ["bash", str(REPO / ".githooks/pre-push"), "origin", "an address"], cwd=self.root, env=self.env,
            input=f"refs/heads/work {commit} {to} {there_now}\n", capture_output=True, text=True,
        )


@pytest.fixture
def project(tmp_path):
    return Project(tmp_path)


def test_a_push_that_breaks_a_rule_is_refused(project):
    project.docker(tests_pass=False)
    result = project.push(project.commit(ROUTES, "new"))
    assert result.returncode == 1
    assert "a rule is broken" in result.stdout


def test_the_commit_is_tested_and_not_the_working_files(project):
    pushed = project.commit(ROUTES, "committed")
    project.write(ROUTES, "not committed")
    assert project.push(pushed).returncode == 0
    with tarfile.open(project.tested) as files:
        assert files.extractfile(ROUTES).read() == b"committed"


def test_a_push_that_changes_no_code_runs_no_tests(project):
    assert project.push(project.commit("README.md", "new")).returncode == 0
    assert not project.tested.exists()


def test_only_what_is_new_since_the_last_push_counts(project):
    before = project.commit(ROUTES, "pushed earlier")
    assert project.push(project.commit("README.md", "new"), there_now=before).returncode == 0
    assert not project.tested.exists()


def test_a_branch_last_pushed_from_another_computer_is_compared_with_main(project):
    assert project.push(project.commit(ROUTES, "new"), there_now="1" * 40).returncode == 0
    assert project.tested.exists()


@pytest.mark.parametrize("push", [
    {"commit": NONE},
    {"to": "refs/tags/v1"},
], ids=["a deleted branch", "a tag"])
def test_deleting_a_branch_or_pushing_a_tag_runs_no_tests(project, push):
    changed = project.commit(ROUTES, "new")
    assert project.push(**{"commit": changed, "there_now": project.main, **push}).returncode == 0
    assert not project.tested.exists()


def test_without_docker_running_the_push_goes_on_and_says_so(project):
    project.stub("docker", "exit 1")
    result = project.push(project.commit(ROUTES, "new"))
    assert result.returncode == 0
    assert "CI will run the rules tests" in result.stdout
