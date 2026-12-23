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

"""Shared code does not name a module: it asks every module for what it supplies (``CivicModule``).

So a module can be added for one city without editing anything else. ``module_names.txt`` beside this file lists
where shared code still names one. Delete a line when you fix it; never add one.
"""

import ast
import re

from tests.rules.test_import_boundaries import LAYERS
from tests.support.paths import REPO

APP = REPO / "api" / "app"
WEB = REPO / "web" / "src"
LISTED = REPO / "tests" / "rules" / "module_names.txt"

# Finding the modules is this package's job, and features are what the modules are made of.
NOT_SHARED = {"modules", *LAYERS["features"].split()}

# The same word with another meaning: tables whose allowed values migrations set, tables named in the audit log,
# the default storage bucket, and a job title.
NOT_THE_MODULE = {
    ("constraints.py", "agendas"), ("constraints.py", "complaints"), ("constraints.py", "permits"),
    ("ai_assistant/executor.py", "agendas"), ("ai_assistant/executor.py", "complaints"),
    ("ai_assistant/executor.py", "permits"), ("ai_assistant/executor.py", "records"),
    ("storage.py", "records"), ("positions.py", "communications"),
}


def _module_ids():
    folder = APP / "modules"
    ids = {p.stem.removesuffix("_module") for p in folder.glob("*_module.py")}
    ids |= {p.parent.name for p in folder.glob("*/__init__.py")}
    assert len(ids) > 10, "The check no longer finds the modules"
    return ids


def _named_on_the_server(ids):
    for path in APP.rglob("*.py"):
        name = str(path.relative_to(APP))
        # What the modules' own assistant tools do. The assistant is a module too, and may name itself.
        if name.startswith("ai_assistant/") and name.endswith(("_tools.py", "rest_actions.py")):
            continue
        if path.relative_to(APP).parts[0].removesuffix(".py") in NOT_SHARED:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            named = isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value in ids
            if named and (name, node.value) not in NOT_THE_MODULE and not name.startswith(f"{node.value}/"):
                yield path, node.value


def _named_on_the_web(ids):
    names = "|".join(sorted(ids))
    named = re.compile(rf"""(['"`])({names})\1|^\s*({names}):|/modules/({names})/""", re.MULTILINE)
    # The other folders of public/ are the features' own pages.
    for path in [*WEB.glob("*.jsx"), *(WEB / "core").rglob("*.js*"), *(WEB / "public" / "home").rglob("*.js*")]:
        if "__tests__" in path.parts:
            continue
        for match in named.finditer(path.read_text(encoding="utf-8")):
            yield path, next(name for name in match.groups()[1:] if name)


def test_shared_code_names_no_new_module():
    ids = _module_ids()
    found = {
        f"{path.relative_to(REPO)} {name}" for path, name in [*_named_on_the_server(ids), *_named_on_the_web(ids)]
    }
    listed = set(LISTED.read_text(encoding="utf-8").split("\n")) - {""}
    new = "".join(f"\n  {line}" for line in sorted(found - listed))
    assert not new, f"Shared code names a module here. Let the module supply this through CivicModule instead:{new}"
    fixed = "".join(f"\n  {line}" for line in sorted(listed - found))
    assert not fixed, f"No longer true, so delete from tests/rules/module_names.txt:{fixed}"


def test_every_folder_of_staff_pages_belongs_to_a_module():
    folders = {p.parent.name for p in (WEB / "modules").glob("*/index.jsx")}
    assert not folders - _module_ids(), f"No server module has these names, so the pages never load: {folders - _module_ids()}"
