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

"""Which stored files a city's keys can name."""

import pytest
from app.tenancy import strip_tenant_prefix, tenant_context, tenant_object_key


def test_each_city_keys_its_files_under_its_own_folder():
    with tenant_context("oak", "tenant_oak"):
        assert tenant_object_key("/agendas/a.pdf") == "tenants/oak/agendas/a.pdf"
        assert tenant_object_key("tenants/oak/agendas/a.pdf") == "tenants/oak/agendas/a.pdf"
        # Another city's folder name only ever leads further into this city's folder.
        assert tenant_object_key("tenants/elm/a.pdf") == "tenants/oak/tenants/elm/a.pdf"
        assert tenant_object_key("") == ""


def test_the_default_city_cannot_name_another_citys_files():
    with tenant_context("default", "public"):
        assert tenant_object_key("agendas/a.pdf") == "agendas/a.pdf"
        with pytest.raises(ValueError, match="Cross-tenant"):
            tenant_object_key("tenants/oak/a.pdf")


@pytest.mark.parametrize("key", ["../a.pdf", "agendas/../../a.pdf", "agendas\\a.pdf", "a\x00.pdf", "a\n.pdf", "a\x7f.pdf"])
def test_keys_that_could_leave_the_folder_are_refused(key):
    with tenant_context("oak", "tenant_oak"), pytest.raises(ValueError):
        tenant_object_key(key)
    with pytest.raises(ValueError):
        strip_tenant_prefix(key)


@pytest.mark.parametrize(("key", "bare"), [
    ("tenants/oak/agendas/a.pdf", "agendas/a.pdf"),
    ("tenants/oak/tenants/elm/a.pdf", "a.pdf"),
    ("tenants/oak", ""),
    ("/agendas/a.pdf", "agendas/a.pdf"),
])
def test_a_city_folder_is_removed_before_a_restore_moves_a_file(key, bare):
    assert strip_tenant_prefix(key) == bare
