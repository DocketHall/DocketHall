"""A module with a folder of its own can be taken out by deleting the folder."""

import json
import os
import shutil
import subprocess
import sys

import pytest

from tests.support.database import create_worker_database
from tests.support.paths import REPO

APP = REPO / "api" / "app"
FOLDERS = sorted(path.parent.name for path in (APP / "modules").glob("*/__init__.py"))

# Prints the modules the app has once it is loaded, and every Python module it imported.
LOADED = """
import json, sys
import app.main
from app import registry
print(json.dumps([sorted(m.id for m in registry.get_all_registered_modules()), sorted(sys.modules)]))
"""
# Prints how many versions of tables the database has recorded once the app has set it up.
STARTED = """
from app.setup import startup
from app.db import pool
startup.prepare()
with pool.connection() as conn:
    print(conn.execute("SELECT COUNT(*) FROM schema_migrations").fetchone()[0])
pool.close()
"""


def _run(code, tmp_path, removed, **env):
    """What ``code`` prints in a new Python process, with a copy of the app that lacks the ``removed`` modules."""
    left_out = {str(APP / "modules" / name) for name in removed}
    copy = tmp_path / "api"
    shutil.copytree(
        APP, copy / "app", ignore=lambda folder, names: [
            # test_security_guard.py makes folders named tmp… here, and takes them away while this copies.
            n for n in names if os.path.join(folder, n) in left_out or n.startswith("tmp")
        ],
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=copy, env={**os.environ, "PYTHONPATH": str(copy), **env}, capture_output=True, text=True, timeout=120,
    )
    assert result.returncode == 0, f"The app does not start without {', '.join(removed)}:\n{result.stderr[-3000:]}"
    return result.stdout.splitlines()[-1]


def _cases():
    """Each folder alone, and all of them together."""
    return [pytest.param([name], id=name) for name in FOLDERS] + [pytest.param(FOLDERS, id="all")]


def test_the_modules_are_found():
    assert {"agendas", "calendar", "codification", "communications", "complaints", "gallery", "permits", "records", "reservations", "spending", "spots", "utilities"} <= set(FOLDERS)


@pytest.mark.parametrize("removed", _cases())
def test_the_app_loads_without_the_folder(removed, tmp_path):
    from app import registry

    everything = {module.id for module in registry.get_all_registered_modules()}
    modules, files = json.loads(_run(LOADED, tmp_path, removed))
    assert set(modules) == everything - set(removed)
    assert not [name for name in files if name.startswith(tuple(f"app.modules.{folder}" for folder in removed))]


@pytest.fixture()
def new_database(api_app):
    """The name of an empty database, on the server the tests use."""
    return create_worker_database("removable")


def test_a_city_that_had_the_modules_still_starts(new_database, tmp_path):
    before = _run(STARTED, tmp_path / "before", [], POSTGRES_DB=new_database)
    assert _run(STARTED, tmp_path / "after", FOLDERS, POSTGRES_DB=new_database) == before


def test_a_new_city_starts_without_the_modules_and_can_be_given_them_later(new_database, tmp_path):
    from app import registry

    without = _run(STARTED, tmp_path / "without", FOLDERS, POSTGRES_DB=new_database)
    given = [module for module in registry.get_all_registered_modules() if module.id in FOLDERS]
    after = int(without) + sum(1 + len(module.migrations) + sum(len(f.versions) for f in module.folded) for module in given)
    assert _run(STARTED, tmp_path / "with", [], POSTGRES_DB=new_database) == str(after)
