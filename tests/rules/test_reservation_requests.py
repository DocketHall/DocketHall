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

"""A reservation request is saved in one place, so every way to send one follows the same rules and tells the same people."""

from tests.support.paths import REPO

APP = REPO / "api" / "app"


def test_a_reservation_is_added_in_one_place():
    callers = [str(p.relative_to(APP)) for p in APP.rglob("*.py")
               for _ in range(p.read_text(encoding="utf-8").count("queries.insert_reservation("))]
    assert callers == ["modules/reservations/reservation_requests.py"]
