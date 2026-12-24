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

"""CI splits the backend tests between jobs, and no test may fall between them."""

from types import SimpleNamespace

import pytest

from tests.support.shards import split

ITEMS = [SimpleNamespace(nodeid=f"tests/test_{f}.py::test_{n}") for f, count in (("a", 5), ("b", 3), ("c", 3), ("d", 1)) for n in range(count)]


def test_the_parts_cover_every_test_once_and_keep_files_whole():
    parts = [split(ITEMS, f"{i}/3")[0] for i in (1, 2, 3)]
    assert sorted(item.nodeid for part in parts for item in part) == sorted(item.nodeid for item in ITEMS)
    files = [{item.nodeid.split("::")[0] for item in part} for part in parts]
    assert sum(len(names) for names in files) == len(set().union(*files))


def test_the_parts_do_not_depend_on_collection_order():
    assert {i.nodeid for i in split(ITEMS, "2/3")[0]} == {i.nodeid for i in split(ITEMS[::-1], "2/3")[0]}


@pytest.mark.parametrize("shard", ["0/3", "4/3"])
def test_a_part_that_does_not_exist_is_refused(shard):
    with pytest.raises(ValueError):
        split(ITEMS, shard)
