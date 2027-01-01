#!/usr/bin/env python3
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


"""Check that every action pinned in a workflow, or in an action of our own, is the commit its version comment names.

A pin looks like `uses: owner/repo@<40-character commit> # v1.2.3`. The tag is looked up
with `git ls-remote` over public HTTPS, so no token is needed.
"""

import os
from pathlib import Path
import re
import subprocess
import sys

GITHUB = Path(__file__).resolve().parent.parent / ".github"
USES = re.compile(r"^\s*(?:-\s*)?uses:\s*(?P<ref>\S+)(?:\s+#\s*(?P<tag>\S+))?")
PIN = re.compile(r"^(?P<repo>[\w.-]+/[\w.-]+)(?:/[\w./-]+)?@(?P<sha>[0-9a-f]{40})$")
TAG = re.compile(r"^v?[0-9][\w.+-]*$")


def tag_commit(ls_remote: str, tag: str) -> str:
    """The commit a tag points at. An annotated tag lists its commit on the `^{}` line."""
    refs = dict(reversed(line.split("\t", 1)) for line in ls_remote.splitlines() if "\t" in line)
    return refs.get(f"refs/tags/{tag}^{{}}") or refs.get(f"refs/tags/{tag}", "")


def ls_remote(repo: str, tag: str) -> str:
    cmd = ["git", "ls-remote", f"https://github.com/{repo}", f"refs/tags/{tag}", f"refs/tags/{tag}^{{}}"]
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    for _ in range(3):
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60, env=env)
        if proc.returncode == 0:
            return proc.stdout
    raise RuntimeError(f"could not read tags of {repo}: {proc.stderr.strip()}")


def check(text: str, lookup=ls_remote) -> list[str]:
    """Problems in one file, as `line: message`."""
    problems = []
    for number, line in enumerate(text.splitlines(), 1):
        match = USES.match(line)
        if not match or match["ref"].startswith("./"):
            continue
        pin = PIN.match(match["ref"])
        tag = match["tag"] or ""
        if not pin or not TAG.match(tag):
            problems.append(f"{number}: {match['ref']} must be a full commit followed by '# <version tag>'")
            continue
        actual = tag_commit(lookup(pin["repo"], tag), tag)
        if actual != pin["sha"]:
            problems.append(f"{number}: {pin['repo']} is pinned to {pin['sha']}, but {tag} is {actual or 'not a tag'}")
    return problems


def files(github: Path = GITHUB) -> list[Path]:
    """Every workflow, and every action of our own that a workflow uses."""
    return sorted(path for kind in ("yml", "yaml") for pattern in (f"workflows/*.{kind}", f"actions/**/action.{kind}") for path in github.glob(pattern))


def main() -> int:
    failed = False
    for path in files():
        for problem in check(path.read_text(encoding="utf-8")):
            print(f"{path.relative_to(GITHUB)}:{problem}", file=sys.stderr)
            failed = True
    if not failed:
        print("Every pinned action matches its version comment.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
