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

"""The script that fills and compares the servers of a deployment rehearsal, and the commands that the guide gives for it."""

from copy import deepcopy
import re
import shlex

import pytest
import yaml

import rehearse
from app.auth.two_factor import verify_totp_step
from tests.support.paths import REPO

WORKFLOW = REPO / ".github/workflows/deployment-rehearsal.yml"
STORED = {
    "tables": {"public.permits": {"rows": 2, "checksum": "a"}, "public.bills": {"rows": 0, "checksum": ""}},
    "files": {"/data/records/a.pdf": "1"},
}


def test_its_code_is_one_that_the_site_accepts():
    secret = "JBSWY3DPEHPK3PXP"
    assert verify_totp_step(secret, rehearse.totp_code(secret, int(rehearse.time.time() // 30)))


def _lose_a_row(now):
    now["tables"]["public.permits"]["rows"] = 1


def _lose_a_table(now):
    del now["tables"]["public.permits"]


def _lose_a_file(now):
    now["files"].clear()


def _change_a_file(now):
    now["files"]["/data/records/a.pdf"] = "2"


def _change_a_row(now):
    now["tables"]["public.permits"]["checksum"] = "b"


def _add_a_row(now):
    now["tables"]["public.bills"]["rows"] = 1


def _add_a_file(now):
    now["files"]["/data/records/b.pdf"] = "1"


@pytest.mark.parametrize("change", [_lose_a_row, _lose_a_table, _lose_a_file, _change_a_file])
def test_a_loss_is_found_after_an_upgrade_and_after_a_restore(change):
    now = deepcopy(STORED)
    change(now)
    assert len(rehearse.differences(STORED, now, upgraded=True)) == 1
    assert len(rehearse.differences(STORED, now, upgraded=False)) == 1


def _drop_an_empty_table(now):
    del now["tables"]["public.bills"]


@pytest.mark.parametrize("change", [_change_a_row, _add_a_row, _add_a_file, _drop_an_empty_table])
def test_an_upgrade_may_change_and_add_what_a_restore_may_not(change):
    now = deepcopy(STORED)
    change(now)
    assert rehearse.differences(STORED, now, upgraded=True) == []
    assert len(rehearse.differences(STORED, now, upgraded=False)) == 1


def test_the_guide_and_the_workflow_give_it_arguments_that_it_knows():
    for file in (REPO / "docs/DEPLOYMENT_REHEARSAL.md", WORKFLOW):
        text = file.read_text(encoding="utf-8").replace("\\\n", " ")
        commands = re.findall(r"python3 (?:scripts/)?rehearse\.py ([^\n;]+)", text)
        assert len(commands) > 5, file
        for command in commands:
            rehearse.arguments().parse_args(shlex.split(command, comments=True))


def test_the_rehearsal_runs_when_a_script_that_it_uses_changes():
    """Followed from the scripts that it starts, through those that they start or read."""
    paths = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))[True]["pull_request"]["paths"]
    todo = {"install-vps.sh", "upgrade.sh", "backup-all.sh", "restore-server.sh", "health-check.sh"}
    used: set[str] = set()
    while todo:
        name = todo.pop()
        used.add(name)
        lines = (REPO / "scripts" / name).read_text(encoding="utf-8").splitlines()
        code = "\n".join(line for line in lines if not line.lstrip().startswith("#"))
        named = set(re.findall(r"(?:^\s*\.|\./|SCRIPT_DIR\}/|\$\(dirname \"\$\{BASH_SOURCE\[0\]\}\"\)/).*?([a-z-]+\.sh)\b", code, re.M))
        todo |= {n for n in named if (REPO / "scripts" / n).exists()} - used
    assert {"deploy.sh", "backup-offsite.sh", "document-storage.sh"} <= used
    assert sorted(used - {p.removeprefix("scripts/") for p in paths}) == []
