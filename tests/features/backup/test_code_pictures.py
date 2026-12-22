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


"""Pictures in the city code are named only in its text, so cleanup and backups have to look for them there."""

import zipfile

import pytest

from tests.support.platform import another_city, store

NAME = "0123456789ab.png"


def _section(conn):
    chapter = conn.execute("INSERT INTO code_chapters (code_prefix, title) VALUES ('99', 'Zoning') RETURNING id").fetchone()[0]
    return conn.execute("INSERT INTO code_sections (chapter_id, section_number, title) VALUES (%s, '99-1', 'Setbacks') RETURNING id",
                        (chapter,)).fetchone()[0]


@pytest.mark.parametrize("only_in_an_earlier_version", [False, True])
@pytest.mark.parametrize("second_city", [False, True])
def test_pictures_of_the_code_are_kept_and_backed_up(api_client, monkeypatch, second_city, only_in_an_earlier_version):
    from app.backup.archive import _build_backup_zip
    from app.backup.storage_admin import _collect_referenced_keys
    from app.db import pool
    from app.tenancy import tenant_context, tenant_object_key

    def check(city, schema):
        with tenant_context(city, schema), pool.connection() as conn:
            section = _section(conn)
            text = f"![Map](/api/codification/images/{section}/{NAME})"
            if only_in_an_earlier_version:
                conn.execute("INSERT INTO code_revisions (section_id, previous_body) VALUES (%s, %s)", (section, text))
            else:
                conn.execute("UPDATE code_sections SET body = %s WHERE id = %s", (text, section))
            conn.commit()
            key = tenant_object_key(f"codification/images/{section}/{NAME}")
            store(key, b"picture")
            assert key in _collect_referenced_keys(conn)[0]
        with tenant_context(city, schema), zipfile.ZipFile(_build_backup_zip(False, "pat")) as archive:
            assert [n for n in archive.namelist() if n.endswith(NAME)]

    if second_city:
        with another_city(monkeypatch) as city:
            check(*city)
    else:
        check("default", "public")
