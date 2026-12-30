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

SCHEMA_RE = re.compile(r"^(public|tenant_[a-z][a-z0-9_]{1,39})$")

_current_slug: ContextVar[str] = ContextVar("dockethall_tenant_slug", default="default")
_current_schema: ContextVar[str] = ContextVar("dockethall_tenant_schema", default="public")


def get_current_tenant_slug() -> str:
    return _current_slug.get()


def get_current_tenant_schema() -> str:
    schema = _current_schema.get()
    if not SCHEMA_RE.match(schema):
        raise RuntimeError(f"Invalid tenant schema name: {schema!r}")
    return schema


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
