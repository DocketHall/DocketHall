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

"""Splits the backend tests between CI jobs."""

from __future__ import annotations

from collections import Counter


def split(items: list, shard: str) -> tuple[list, list]:
    """The tests of one part, and the rest. `shard` is "index/total", counting from 1.

    A file stays whole. Files go, largest first, to the part with the fewest tests, so every
    job and every worker works out the same parts whatever order the tests were collected in.
    """
    index, total = (int(n) for n in shard.split("/"))
    if not 1 <= index <= total:
        raise ValueError(f"TEST_SHARD must be 1/{total} to {total}/{total}, not {shard!r}")
    counts = Counter(item.nodeid.split("::", 1)[0] for item in items)
    sizes = [0] * total
    part_of = {}
    for name in sorted(counts, key=lambda n: (-counts[n], n)):
        part_of[name] = sizes.index(min(sizes))
        sizes[part_of[name]] += counts[name]
    kept, dropped = [], []
    for item in items:
        (kept if part_of[item.nodeid.split("::", 1)[0]] == index - 1 else dropped).append(item)
    return kept, dropped
