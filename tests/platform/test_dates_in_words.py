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

"""Dates in messages read as people write them."""

from datetime import date

import pytest

from app.dates import in_words


@pytest.mark.parametrize(("stored", "said"), [
    ("2027-01-12", "January 12, 2027"),
    (date(2026, 12, 1), "December 1, 2026"),
    ("Upon receipt", "Upon receipt"),
    ("", ""),
    (None, ""),
])
def test_a_stored_date_is_put_in_words(stored, said):
    assert in_words(stored) == said
