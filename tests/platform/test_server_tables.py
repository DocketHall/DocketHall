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

"""The tables that all cities on a server share are changed by numbered migrations."""
import pytest

from app.schema_changes import server_tables
from app.schema_changes.migration import Migration
from tests.support.payments import sql

pytestmark = pytest.mark.usefixtures("api_client")

RECORDED = "SELECT array_agg(version ORDER BY version) FROM public.server_migrations"


def test_a_server_has_them_after_it_starts():
    assert sql(RECORDED) == ([change.version for change in server_tables.MIGRATIONS],)
    assert sql("SELECT status FROM public.platform_tenants WHERE slug = 'default'") == ("active",)


def test_a_server_from_before_they_were_numbered_keeps_what_it_has():
    sql("INSERT INTO public.revoked_platform_tokens VALUES ('signed out', now() + interval '1 hour')")
    sql("DROP TABLE public.server_migrations")
    assert server_tables.bring_up_to_date() == [change.version for change in server_tables.MIGRATIONS]
    assert sql("SELECT count(*) FROM public.revoked_platform_tokens WHERE token_hash = 'signed out'") == (1,)


def test_each_change_is_made_once(monkeypatch):
    change = Migration(version="9999", name="contact", up="ALTER TABLE public.platform_tenants ADD COLUMN contact TEXT")
    monkeypatch.setattr(server_tables, "MIGRATIONS", (*server_tables.MIGRATIONS, change))
    assert [server_tables.bring_up_to_date() for _ in range(2)] == [["9999"], []]
    sql("ALTER TABLE public.platform_tenants DROP COLUMN contact")
    sql("DELETE FROM public.server_migrations WHERE version = '9999'")
