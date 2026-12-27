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

"""What people type is checked by one rule for each kind of input, so that every screen gives the same answer."""

import re

from tests.support.paths import REPO

APP = REPO / "api" / "app"


def _python():
    return {str(p.relative_to(APP)): p.read_text(encoding="utf-8") for p in sorted(APP.rglob("*.py"))}


# Where a password is hashed. The first two are for passwords people choose; the others make random ones.
_CHOSEN = {"sign_in/registration.py", "sign_in/password_routes.py"}
_RANDOM = {"auth/schema.py", "sign_in/session_routes.py", "sso.py", "users.py"}


def test_a_password_somebody_chooses_passes_the_one_rule():
    hashes = {name for name, text in _python().items() if "hash_password(" in text and name != "auth/passwords.py"}
    assert hashes == _CHOSEN | _RANDOM, "Check a chosen password with validate_password_strength, then list the file here."
    assert {name for name in hashes if "validate_password_strength(" in _python()[name]} == _CHOSEN


def test_nothing_else_measures_a_password():
    """The password of a backup archive encrypts a file, so it has a rule of its own."""
    measures = re.compile(r"len\([\w.]*password\w*(?:\.strip\(\))?\)")
    assert {name for name, text in _python().items() if measures.search(text)} == {"auth/passwords.py", "backup/offsite.py"}
