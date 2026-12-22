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

"""Keeps the tests findable: sorted by what they cover, and named for it."""

import re

from tests.support.paths import REPO

TESTS = REPO / "tests"
FILES = [p.relative_to(TESTS) for p in TESTS.rglob("test_*.py")]


def test_every_test_file_is_in_a_folder_the_readme_describes():
    stray = [str(p) for p in FILES if p.parts[0] not in ("features", "platform", "rules", "journeys")]
    stray += [str(p) for p in FILES if p.parts[0] == "features" and len(p.parts) != 3]
    assert not stray, f"Move these, see tests/README.md: {stray}"


def test_files_are_named_for_behavior_not_for_a_review():
    named = [str(p) for p in FILES if re.search(r"round_?\d|audit_\d|regressions|hardening|\d{2,}", p.stem)]
    assert not named, f"Name these for what they cover, see tests/README.md: {named}"
