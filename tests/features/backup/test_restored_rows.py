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

"""How each archived row is changed, or refused, before a restore writes it."""

import pytest
from app.backup import archive
from app.tenancy import tenant_context
from fastapi import HTTPException

PUBLIC_HOOK = {"target_url": "https://8.8.8.8/hook", "secret": "s"}
KEYED = {"provider": "gemini_ai", "api_key": "stored", "config": {}}


@pytest.fixture(autouse=True)
def _https_only(monkeypatch):
    monkeypatch.delenv("ALLOW_INSECURE_HTTP_WEBHOOKS", raising=False)
    monkeypatch.delenv("ALLOW_PRIVATE_S3_ENDPOINT", raising=False)


@pytest.mark.parametrize(("table", "row"), [
    ("outbound_webhooks", PUBLIC_HOOK),
    ("core_integrations", KEYED),
    ("core_integrations", {"provider": "offsite_backup_policy", "api_key": "", "config": {}}),
])
def test_a_safe_row_keeps_its_switch(table, row):
    assert not archive._must_stay_off(table, row)


@pytest.mark.parametrize(("table", "row"), [
    ("outbound_webhooks", {**PUBLIC_HOOK, "secret": " "}),
    ("outbound_webhooks", {**PUBLIC_HOOK, "target_url": "https://127.0.0.1/hook"}),
    ("outbound_webhooks", {**PUBLIC_HOOK, "target_url": "http://8.8.8.8/hook"}),
    ("core_integrations", {**KEYED, "api_key": ""}),
    ("core_integrations", {**KEYED, "config": {"url": "https://10.0.0.5/"}}),
    ("core_integrations", {**KEYED, "config": {"external_search_urls": ["https://192.168.1.1/"]}}),
])
def test_an_unsafe_or_incomplete_row_is_restored_switched_off(table, row):
    assert archive._must_stay_off(table, row)
    cols = list(row) + ["enabled"]
    restored = archive._restored_row(table, cols, set(), {**row, "enabled": True}, True, {})
    assert restored[-1] is False


def test_fields_older_archives_left_empty_are_filled():
    assert archive._restored_value("users", "email", None, set()) == ""
    assert archive._restored_value("code_sections", "node_type", "", set()) == "section"
    assert archive._restored_value("public_subscriptions", "token", None, set())
    assert archive._restored_value("public_subscriptions", "token", "kept", set()) == "kept"
    assert archive._restored_value("users", "permissions", None, {"permissions"}).obj == []
    assert archive._restored_value("core_modules", "features", None, {"features"}) is None
    assert archive._restored_value("core_modules", "features", {"a": True}, {"features"}).obj == {"a": True}


def test_references_follow_the_same_people_when_accounts_are_not_restored():
    cols = ["id", "created_by", "applicant_user_id", "user_id", "title"]
    row = {"id": 1, "created_by": 1, "applicant_user_id": 2, "user_id": None, "title": "T"}
    assert archive._restored_row("permits", cols, set(), row, False, {1: 9}) == (1, 9, None, None, "T")
    assert archive._restored_row("permits", cols, set(), row, True, {1: 9}) == (1, 1, 2, None, "T")


def test_file_references_move_into_the_restoring_citys_folder():
    row = {"object_key": "tenants/elm/permits/a.pdf"}
    with tenant_context("oak", "tenant_oak"):
        assert archive._restored_row("permit_documents", ["object_key"], set(), row, True, {}) == (
            "tenants/oak/permits/a.pdf",)


def test_a_file_reference_that_leaves_storage_is_refused():
    with tenant_context("default", "public"), pytest.raises(HTTPException) as refused:
        archive._restored_object_key("permits/../../a.pdf")
    assert refused.value.status_code == 400


def test_restoring_accounts_needs_an_active_administrator():
    archive._require_active_admin([{"role": "Admin ", "is_active": True}])
    for users in ([], [{"role": "admin", "is_active": False}], [{"role": "admin_staff", "is_active": True}]):
        with pytest.raises(HTTPException):
            archive._require_active_admin(users)
