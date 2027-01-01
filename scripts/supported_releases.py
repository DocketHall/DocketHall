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

"""The releases that a city can upgrade from: ``scripts/supported-releases.json`` and what is saved of each.

    python scripts/supported_releases.py add v1.1.0 --saved DOWNLOADED_FOLDER    (needs Python only)
    python scripts/supported_releases.py check v1.1.0                            (needs the app's packages)

``add`` lists a release before it is tagged and keeps the database and backup that CI saved with that version.
``check`` is run by the release workflow, which publishes nothing for a release that is missing here.
See "How old a version can be upgraded" in docs/RELEASE_PROCESS.md.

In the file, ``migrations`` holds a hash of every migration that was ever released. Each release names those it has, under
``shared`` or the module's id, and those that were already folded into its starting tables. Servers read ``oldest_direct``
from the version they are about to install (scripts/upgrade-path.sh).
"""

from __future__ import annotations

import argparse
from collections.abc import Iterator
from datetime import date
import hashlib
import inspect
import json
from pathlib import Path
import re
import shutil
import sys

REPO = Path(__file__).resolve().parents[1]
LISTED = REPO / "scripts" / "supported-releases.json"
SAVED = REPO / "tests" / "releases"
DATABASE, BACKUP, MIGRATIONS = "database.sql.gz", "backup.zip.enc", "migrations.json"
SHARED = "shared"
YEARS = 2

_RELEASE = re.compile(r"v\d+\.\d+\.\d+")


def read_list(path: Path = LISTED) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _number(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version[1:].split("."))


def _hash(change) -> str:
    """Of the SQL, or of the function's own source."""
    text = inspect.getsource(change) if callable(change) else change
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def in_the_app() -> dict:
    """What this version has: ``migrations`` with a hash of each, and ``folded`` with the last release that had each."""
    sys.path.insert(0, str(REPO / "api"))
    from app import migrations
    from app.modules import find_modules

    parts = [(SHARED, migrations.MIGRATIONS, migrations.FOLDED), *((m.id, m.migrations, m.folded) for m in find_modules())]
    return {
        "migrations": {name: {m.version: _hash(m.up) for m in changes} for name, changes, _ in parts},
        "folded": {name: {v: f.last_release for f in folded for v in f.versions} for name, _, folded in parts},
    }


def direct(listed: dict) -> list[str]:
    """The listed releases that this version can update directly, oldest first."""
    oldest = listed["oldest_direct"]
    versions = sorted((r["version"] for r in listed["releases"]), key=_number)
    return [v for v in versions if not oldest or _number(v) >= _number(oldest)]


def _years_before(day: date) -> date:
    try:
        return day.replace(year=day.year - YEARS)
    except ValueError:  # 29 February
        return day.replace(year=day.year - YEARS, day=28)


def _wrong_entries(listed: dict) -> list[str]:
    found = []
    versions = [r["version"] for r in listed["releases"]]
    found += [f"{v} is not a release such as v1.1.0" for v in versions if not _RELEASE.fullmatch(v)]
    found += [f"{v} is listed twice" for v in sorted(set(versions)) if versions.count(v) > 1]
    for r in listed["releases"]:
        try:
            date.fromisoformat(r["date"])
        except ValueError:
            found.append(f"{r['version']} has no date such as 2027-02-01")
    oldest = listed["oldest_direct"]
    if oldest is not None and oldest not in versions:
        found.append(f"oldest_direct is {oldest}, which is not listed")
    elif oldest is not None and not oldest.endswith(".0"):
        # A server on a later release does not contain a patch tagged on a release branch, and would count as too old.
        found.append(f"oldest_direct is {oldest}. Name the first release of a branch, such as v1.1.0")
    return found


def _has(entry: dict, name: str) -> list[str]:
    """What cities on this release have recorded of the shared tables or a module's."""
    return [*entry["migrations"].get(name, ()), *entry["folded"].get(name, ())]


def _lost_or_changed(listed: dict, app: dict) -> Iterator[str]:
    current, folded = app["migrations"], app["folded"]
    for r in listed["releases"]:
        for name in sorted(r["migrations"].keys() & current.keys()):  # a module that was taken out leaves its tables as they are
            for version in _has(r, name):
                if version in folded[name]:
                    continue
                released = f"{name} {version} was released in {r['version']}"
                if version not in current[name]:
                    yield f"{released} and is gone. Put it back, or fold it"
                elif current[name][version] != listed["migrations"][name][version]:
                    yield f"{released} and has changed. Put it back, and add another"


def _wrongly_folded(listed: dict, app: dict, may_upgrade: list[dict]) -> Iterator[str]:
    """``may_upgrade`` are the releases from which cities may upgrade directly."""
    had_it = {(r["version"], name, v) for r in listed["releases"] for name, vs in r["migrations"].items() for v in vs}
    released = {(name, v) for _, name, v in had_it}
    for name, version, last in ((name, v, last) for name, vs in app["folded"].items() for v, last in vs.items()):
        what = f"{name} {version} is folded"
        if version in app["migrations"][name]:
            yield f"{what} and still a migration"
        if last is None:  # before the first release
            if (name, version) in released:
                yield f"{what} without a last release, but a listed release has it as a migration. Name the last one"
        elif (last, name, version) not in had_it:
            yield f"{what}, but {last} is not a listed release that has it as a migration"
        if last is not None and not listed["oldest_direct"]:
            yield f"{what}, so oldest_direct must name the oldest release that has it"
        for r in may_upgrade:
            # Where the module was not there yet, its tables are made as they are now.
            if name in r["migrations"] and version not in _has(r, name):
                yield f"{what}, but {r['version']} does not have it, and cities may still upgrade from there"


def problems(listed: dict, app: dict, today: date) -> list[str]:
    """Why a city on a release of the last two years could not upgrade to this version."""
    if wrong := _wrong_entries(listed):
        return wrong
    since, accepted = _years_before(today), direct(listed)
    entries = sorted(listed["releases"], key=lambda r: _number(r["version"]))
    recent = [r["version"] for r in entries if date.fromisoformat(r["date"]) >= since]
    may_upgrade = [r for r in entries if r["version"] in {*recent, *accepted}]
    found = [
        *_lost_or_changed(listed, app),
        *(f"{v} is less than two years old, so oldest_direct cannot be later" for v in recent if v not in accepted),
        *_wrongly_folded(listed, app, may_upgrade),
    ]
    return list(dict.fromkeys(found))


def missing_files(listed: dict, folder: Path = SAVED) -> list[str]:
    """What should be saved of each release that can be upgraded directly, and is not."""
    paths = [folder / version / name for version in direct(listed) for name in (DATABASE, BACKUP)]
    return [str(path.relative_to(folder)) for path in paths if not path.is_file() or not path.stat().st_size]


def _differing_parts(entry: dict, app: dict) -> list[str]:
    return [part for part in ("migrations", "folded") if {name: list(v) for name, v in app[part].items()} != entry[part]]


def _has_the_tables_of_a_listed_release(listed: dict, app: dict) -> bool:
    """Whether this version has exactly the migrations of a listed release, each with what it did there."""
    return any(not _differing_parts(r, app) for r in listed["releases"]) and not [*_lost_or_changed(listed, app)]


def not_ready(version: str, listed: dict, app: dict, folder: Path = SAVED) -> list[str]:
    """Why this release must not be published."""
    entry = next((r for r in listed["releases"] if r["version"] == version), None)
    missing = [f"{name} is missing" for name in missing_files(listed, folder)]
    if entry is None:
        if not version.startswith("v0."):
            return [f"{version} is not in {LISTED.name}"]
        # A pilot release need not be listed when upgrades from it are tested already, by a listed one with the same tables.
        if not _has_the_tables_of_a_listed_release(listed, app):
            return [f"{version} is not in {LISTED.name}, and no listed release has the same migrations"]
        return missing
    found = missing
    for part in _differing_parts(entry, app):
        found.append(f"The {part} listed for {version} are not those of this version. Add it again with what CI saved")
    return found


def add(version: str, saved: Path, day: date, path: Path = LISTED, folder: Path = SAVED) -> None:
    """List a release, or replace its entry, and keep its files."""
    if not _RELEASE.fullmatch(version):
        raise ValueError(f"{version} is not a release such as v1.1.0")
    listed = read_list(path)
    app = json.loads((saved / MIGRATIONS).read_text(encoding="utf-8"))
    for name, hashes in app["migrations"].items():
        known = listed["migrations"].setdefault(name, {})
        others = [r for r in listed["releases"] if r["version"] != version]
        for number, value in hashes.items():
            if known.get(number, value) != value and any(number in r["migrations"].get(name, ()) for r in others):
                raise ValueError(f"{name} {number} has changed since it was released")
            known[number] = value
    entry = {
        "version": version, "date": day.isoformat(),
        **{part: {name: list(v) for name, v in app[part].items()} for part in ("migrations", "folded")},
    }
    listed["releases"] = sorted([*(r for r in listed["releases"] if r["version"] != version), entry], key=lambda r: _number(r["version"]))
    (folder / version).mkdir(parents=True, exist_ok=True)
    for name in (DATABASE, BACKUP):
        shutil.copyfile(saved / name, folder / version / name)
    path.write_text(json.dumps(listed, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="The releases that a city can upgrade from.")
    commands = parser.add_subparsers(dest="command", required=True)
    adding = commands.add_parser("add", help="list a release and keep what CI saved of it")
    adding.add_argument("version")
    adding.add_argument("--saved", type=Path, required=True, help="the unpacked saved-release artifact of the CI run")
    adding.add_argument("--date", type=date.fromisoformat, default=date.today(), help="the day it is released, if not today")
    commands.add_parser("check", help="refuse a release that is not listed").add_argument("version")
    args = parser.parse_args()
    if args.command == "add":
        add(args.version, args.saved, args.date)
        print(f"Listed {args.version}. Commit {LISTED.relative_to(REPO)} and {(SAVED / args.version).relative_to(REPO)}.")
        return 0
    found = not_ready(args.version, read_list(), in_the_app())
    for problem in found:
        print(f"::error::{problem}", file=sys.stderr)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
