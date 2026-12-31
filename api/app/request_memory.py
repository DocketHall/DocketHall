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

"""What the request being handled has looked up already, so that it asks the database once.

Which modules are on, the city's time zone and its address are read by many small functions, often several times for one
page. ``once`` keeps the answer until the request ends. Outside a request, as in a background job, it asks each time.

Whoever changes one of these calls ``forget``, so that the rest of the same request sees the change.
"""
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

from .tenant_state import get_current_tenant_schema

# An answer that is sent slowly, such as the assistant's, must still see a change that somebody else makes.
_SECONDS = 5

# The dictionary is shared with the threads that a request starts: they get a copy of the context, not of what is in it.
_kept: ContextVar[dict[tuple[str, str], tuple[float, Any]] | None] = ContextVar("kept_for_request", default=None)


@contextmanager
def one_request() -> Iterator[None]:
    token = _kept.set({})
    try:
        yield
    finally:
        _kept.reset(token)


def once[T](what: str, look_up: Callable[[], T]) -> T:
    """The answer of ``look_up``, asked for once in a request. Do not change what it returns: others get the same object."""
    kept = _kept.get()
    if kept is None:
        return look_up()
    key = (get_current_tenant_schema(), what)
    found = kept.get(key)
    if found is None or time.monotonic() - found[0] > _SECONDS:
        found = kept[key] = (time.monotonic(), look_up())
    return found[1]


def forget(what: str) -> None:
    kept = _kept.get()
    if kept is not None:
        kept.pop((get_current_tenant_schema(), what), None)
