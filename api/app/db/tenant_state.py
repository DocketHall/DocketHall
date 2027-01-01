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

"""Which city the current request is for. The database pool reads this, so it imports nothing from the app."""
import re
from contextlib import contextmanager
from contextvars import ContextVar

from ..env import settings as env_settings

SCHEMA_RE = re.compile(r"^(public|tenant_[a-z][a-z0-9_]{1,39})$")

_current_slug: ContextVar[str | None] = ContextVar("dockethall_tenant_slug", default=None)
_current_schema: ContextVar[str | None] = ContextVar("dockethall_tenant_schema", default=None)


class NoCityError(RuntimeError):
    """Work that belongs to a city was started without one, on a server with several."""

    def __init__(self) -> None:
        super().__init__("This work names no city. Run it inside tenant_context(), so that it cannot reach another city's records")


def _or_the_only_city(value: str | None, only: str) -> str:
    if value is not None:
        return value
    if env_settings.multi_tenant:
        raise NoCityError
    return only


def get_current_tenant_slug() -> str:
    return _or_the_only_city(_current_slug.get(), "default")


def tenant_slug_or_server() -> str:
    """For limits and logs, which also cover requests to the server itself: those count under ``default``."""
    return _current_slug.get() or "default"


def has_city() -> bool:
    """False in a request to the server itself, such as one that adds a city."""
    return _current_slug.get() is not None or not env_settings.multi_tenant


def get_current_tenant_schema() -> str:
    schema = _or_the_only_city(_current_schema.get(), "public")
    if not SCHEMA_RE.match(schema):
        raise RuntimeError(f"Invalid tenant schema name: {schema!r}")
    return schema


# Cities whose upgrade failed when this process started. Their tables may not fit the code, so nothing may use them.
_set_aside: set[str] = set()


def set_aside(slug: str) -> None:
    _set_aside.add(slug)


def open_all_again() -> None:
    _set_aside.clear()


def is_set_aside(slug: str) -> bool:
    return slug in _set_aside


def cities_set_aside() -> list[str]:
    return sorted(_set_aside)


@contextmanager
def tenant_context(slug: str, schema: str):
    if not SCHEMA_RE.match(schema):
        raise ValueError(f"Invalid tenant schema name: {schema!r}")
    tok_slug = _current_slug.set(slug)
    tok_schema = _current_schema.set(schema)
    try:
        yield
    finally:
        _current_schema.reset(tok_schema)
        _current_slug.reset(tok_slug)
