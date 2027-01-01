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

"""What a release gave to cities is still there for two years, so that they can upgrade directly."""

from copy import deepcopy
from datetime import date
import json

import pytest

import supported_releases as releases

TODAY = date(2030, 6, 1)


def test_cities_on_every_listed_release_can_upgrade():
    listed = releases.read_list()
    assert releases.problems(listed, releases.in_the_app(), date.today()) == []
    assert releases.missing_files(listed) == [], "Save these with scripts/supported_releases.py (docs/RELEASE_PROCESS.md)"


def test_nothing_is_kept_of_a_release_that_is_not_listed():
    kept = {path.name for path in releases.SAVED.iterdir() if path.is_dir()} if releases.SAVED.exists() else set()
    assert kept <= set(releases.direct(releases.read_list()))


def _release(version, day, shared, *, folded=(), **modules):
    return {
        "version": version, "date": day,
        "migrations": {"shared": list(shared), **{name: list(v) for name, v in modules.items()}},
        "folded": {"shared": list(folded)},
    }


@pytest.fixture()
def listed():
    """Two old releases and two of the last two years, all with migrations of a module that the first did not have."""
    return {
        "oldest_direct": None,
        "releases": [
            _release("v1.0.0", "2027-01-01", ["0001"]),
            _release("v1.1.0", "2027-09-01", ["0001", "0002"], plots=["0001"]),
            _release("v1.2.0", "2028-09-01", ["0001", "0002", "0003"], plots=["0001"]),
            _release("v1.10.0", "2030-01-01", ["0001", "0002", "0003"], plots=["0001", "0002"]),
        ],
        "migrations": {"shared": {"0001": "a", "0002": "b", "0003": "c"}, "plots": {"0001": "d", "0002": "e"}},
    }


@pytest.fixture()
def app(listed):
    """The version that comes next, with one more migration."""
    current = deepcopy(listed["migrations"])
    current["shared"]["0004"] = "f"
    return {"migrations": current, "folded": {"shared": {}, "plots": {}}}


def _fold(app, listed, name, versions, last="v1.10.0", oldest="v1.1.0"):
    for version in versions:
        del app["migrations"][name][version]
        app["folded"][name][version] = last
    listed["oldest_direct"] = oldest


def test_new_migrations_are_no_problem(listed, app):
    assert releases.problems(listed, app, TODAY) == []


def test_a_released_migration_must_not_disappear_or_change(listed, app):
    del app["migrations"]["shared"]["0003"]
    app["migrations"]["plots"]["0001"] = "other"
    found = releases.problems(listed, app, TODAY)
    assert "shared 0003 was released in v1.2.0 and is gone. Put it back, or fold it" in found
    assert "plots 0001 was released in v1.1.0 and has changed. Put it back, and add another" in found
    assert not [problem for problem in found if "0004" in problem or "0002" in problem]


def test_what_every_release_of_two_years_has_may_be_folded(listed, app):
    _fold(app, listed, "shared", ["0001", "0002"])
    _fold(app, listed, "plots", ["0001"])
    assert releases.problems(listed, app, TODAY) == []


def test_what_a_recent_release_lacks_must_not_be_folded(listed, app):
    _fold(app, listed, "plots", ["0001", "0002"], oldest="v1.2.0")
    assert releases.problems(listed, app, TODAY) == [
        "plots 0002 is folded, but v1.2.0 does not have it, and cities may still upgrade from there",
    ]
    # Two years after it, nobody may expect to upgrade directly from v1.2.0.
    listed["oldest_direct"] = "v1.10.0"
    assert releases.problems(listed, app, date(2030, 8, 31)) == [
        "v1.2.0 is less than two years old, so oldest_direct cannot be later",
        "plots 0002 is folded, but v1.2.0 does not have it, and cities may still upgrade from there",
    ]
    assert releases.problems(listed, app, date(2030, 9, 2)) == []


def test_an_older_release_must_not_be_offered_what_it_lacks(listed, app):
    _fold(app, listed, "shared", ["0001", "0002"], oldest="v1.0.0")
    assert releases.problems(listed, app, TODAY) == [
        "shared 0002 is folded, but v1.0.0 does not have it, and cities may still upgrade from there",
    ]


def test_a_module_that_a_release_did_not_have_yet_does_not_hinder_folding(listed, app):
    _fold(app, listed, "plots", ["0001"], oldest="v1.0.0")
    assert releases.problems(listed, app, TODAY) == []


def test_folding_names_a_release_that_has_the_migration_and_the_oldest_that_can_upgrade(listed, app):
    _fold(app, listed, "shared", ["0002"], last="v1.0.0", oldest=None)
    found = releases.problems(listed, app, TODAY)
    assert "shared 0002 is folded, but v1.0.0 is not a listed release that has it as a migration" in found
    assert "shared 0002 is folded, so oldest_direct must name the oldest release that has it" in found
    app["migrations"]["shared"]["0002"] = "b"
    assert "shared 0002 is folded and still a migration" in releases.problems(listed, app, TODAY)


def test_what_was_folded_before_the_first_release_needs_no_listed_release(listed, app):
    del app["migrations"]["shared"]["0001"]
    app["folded"]["shared"]["0001"] = None
    assert "shared 0001 is folded without a last release, but a listed release has it as a migration. Name the last one" in releases.problems(listed, app, TODAY)
    for release in listed["releases"]:
        release["migrations"]["shared"].remove("0001")
        release["folded"]["shared"].append("0001")
    assert releases.problems(listed, app, TODAY) == []
    listed["releases"][-1]["folded"]["shared"] = []
    assert releases.problems(listed, app, TODAY) == [
        "shared 0001 is folded, but v1.10.0 does not have it, and cities may still upgrade from there",
    ]


def test_what_was_folded_in_a_release_stays_folded(listed, app):
    _fold(app, listed, "shared", ["0001"])
    listed["releases"].append(_release("v2.0.0", "2030-05-01", ["0002", "0003", "0004"], folded=["0001"], plots=["0001", "0002"]))
    listed["migrations"]["shared"]["0004"] = "f"
    assert releases.problems(listed, app, TODAY) == []
    app["folded"]["shared"] = {}
    assert "shared 0001 was released in v2.0.0 and is gone. Put it back, or fold it" in releases.problems(listed, app, TODAY)


def test_a_module_that_was_taken_out_is_no_problem(listed, app):
    for part in app.values():
        del part["plots"]
    assert releases.problems(listed, app, TODAY) == []


@pytest.mark.parametrize(("oldest", "says"), [
    ("v1.3.0", "which is not listed"),
    ("v1.10.1", "Name the first release of a branch"),
])
def test_the_oldest_release_is_one_that_later_ones_contain(listed, app, oldest, says):
    listed["releases"].append(_release("v1.10.1", "2030-02-01", ["0001"]))
    listed["oldest_direct"] = oldest
    [problem] = releases.problems(listed, app, TODAY)
    assert says in problem


def test_two_years_are_counted_from_a_leap_day_too(listed, app):
    assert releases.problems(listed, app, date(2032, 2, 29)) == []


@pytest.fixture()
def made(tmp_path):
    """An empty list, and what CI saved of a version."""
    path, saved, kept = tmp_path / "list.json", tmp_path / "saved", tmp_path / "kept"
    path.write_text(json.dumps({"oldest_direct": None, "releases": [], "migrations": {}}), encoding="utf-8")
    saved.mkdir()
    for name in (releases.DATABASE, releases.BACKUP):
        (saved / name).write_bytes(b"saved")
    app = {"migrations": {"shared": {"0001": "a"}, "plots": {}}, "folded": {"shared": {}, "plots": {}}}
    (saved / releases.MIGRATIONS).write_text(json.dumps(app), encoding="utf-8")
    return path, saved, kept, app


def test_a_release_is_published_only_once_it_is_listed_with_its_files(made):
    path, saved, kept, app = made
    assert releases.not_ready("v1.1.0", releases.read_list(path), app, kept) == ["v1.1.0 is not in supported-releases.json"]
    releases.add("v1.1.0", saved, date(2027, 2, 1), path, kept)
    listed = releases.read_list(path)
    assert releases.not_ready("v1.1.0", listed, app, kept) == []
    assert releases.problems(listed, app, date(2027, 2, 1)) == []

    (kept / "v1.1.0" / releases.DATABASE).unlink()
    assert releases.not_ready("v1.1.0", listed, app, kept) == ["v1.1.0/database.sql.gz is missing"]
    app["migrations"]["shared"]["0002"] = "b"
    assert "Add it again with what CI saved" in releases.not_ready("v1.1.0", listed, app, kept)[-1]


def test_a_pilot_release_need_not_be_listed_while_the_tables_are_those_of_a_listed_one(made):
    path, saved, kept, app = made
    unlisted = "v0.9.1 is not in supported-releases.json, and no listed release has the same migrations"
    assert releases.not_ready("v0.9.1", releases.read_list(path), app, kept) == [unlisted]
    releases.add("v0.9.0", saved, date(2027, 2, 1), path, kept)
    listed = releases.read_list(path)
    assert releases.not_ready("v0.9.1", listed, app, kept) == []
    assert releases.not_ready("v1.0.0", listed, app, kept) == ["v1.0.0 is not in supported-releases.json"]

    changed, added = deepcopy(app), deepcopy(app)
    changed["migrations"]["shared"]["0001"] = "other"
    added["migrations"]["shared"]["0099"] = "new"
    assert releases.not_ready("v0.9.1", listed, changed, kept) == [unlisted]
    assert releases.not_ready("v0.9.1", listed, added, kept) == [unlisted]

    (kept / "v0.9.0" / releases.BACKUP).unlink()
    assert releases.not_ready("v0.9.1", listed, app, kept) == ["v0.9.0/backup.zip.enc is missing"]


def test_adding_a_release_again_replaces_it_but_not_what_others_have(made):
    path, saved, kept, app = made
    releases.add("v1.2.0", saved, date(2027, 2, 1), path, kept)
    app["migrations"]["shared"]["0001"] = "changed before the release"
    (saved / releases.MIGRATIONS).write_text(json.dumps(app), encoding="utf-8")
    releases.add("v1.2.0", saved, date(2027, 2, 2), path, kept)
    listed = releases.read_list(path)
    assert [(r["version"], r["date"]) for r in listed["releases"]] == [("v1.2.0", "2027-02-02")]
    assert listed["migrations"]["shared"] == {"0001": "changed before the release"}

    app["migrations"]["shared"]["0001"] = "changed after it"
    (saved / releases.MIGRATIONS).write_text(json.dumps(app), encoding="utf-8")
    with pytest.raises(ValueError, match="shared 0001 has changed"):
        releases.add("v1.10.0", saved, date(2027, 3, 1), path, kept)
    with pytest.raises(ValueError, match="not a release"):
        releases.add("../v1", saved, date(2027, 3, 1), path, kept)
