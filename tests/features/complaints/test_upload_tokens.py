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


"""Someone who filed without an account may add files for a short time, with a token only they were given."""

import pytest

from app.migrations import BASELINE_VERSION
from tests.support.complaints import attach, file_complaint
from tests.support.payments import ok, sql


def test_the_token_opens_only_the_complaint_it_came_with(anon_client):
    first, second = (file_complaint(anon_client, conduct_description="Tall grass") for _ in range(2))
    assert len(first["upload_token"]) >= 40
    ok(attach(anon_client, first, upload_token=first["upload_token"]))
    for token in (second["upload_token"], first["upload_token"][:-1], ""):
        assert attach(anon_client, first, upload_token=token).status_code == 403


def test_the_token_itself_is_not_kept(anon_client):
    complaint = file_complaint(anon_client)
    row = sql("SELECT row_to_json(c)::text FROM complaints c WHERE id = %s", complaint["id"])[0]
    assert complaint["upload_token"] not in row


@pytest.mark.parametrize("change", ["upload_token_hash = ''", "created_at = now() - interval '11 minutes'"], ids=["no token", "too late"])
def test_a_complaint_stops_taking_files_from_outside(anon_client, change):
    complaint = file_complaint(anon_client)
    sql(f"UPDATE complaints SET {change} WHERE id = %s", complaint["id"])
    for token in (complaint["upload_token"], ""):
        assert attach(anon_client, complaint, upload_token=token).status_code == 403


def test_someone_with_an_account_gets_no_token(applicant_client):
    assert "upload_token" not in file_complaint(applicant_client)


def test_an_older_database_gains_the_token_column_at_startup(anon_client):
    from app.complaints.schema import bootstrap

    sql("ALTER TABLE complaints DROP COLUMN upload_token_hash")
    sql("DELETE FROM schema_migrations WHERE version = %s", BASELINE_VERSION)
    bootstrap()
    sql("ALTER TABLE complaints DROP COLUMN citation_amount")  # a later migration removed what this SQL adds again
    complaint = file_complaint(anon_client)
    ok(attach(anon_client, complaint, upload_token=complaint["upload_token"]))
