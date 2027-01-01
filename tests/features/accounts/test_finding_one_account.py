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


"""Looking up one account, or one link sent to it, finds that one. Each is asked for two, so that the first in the table is not enough."""

from datetime import timedelta

import pytest

from tests.support.accounts import make_user
from tests.support.payments import sql


@pytest.fixture()
def two(api_client):
    """Two accounts that share nothing. Only the second has two-factor sign-in and a temporary password."""
    return [
        make_user("admin_staff", title="Clerk", email_verified=True, sso_subject="subject-1"),
        make_user("read_only", title="Mayor", totp_enabled=True, totp_secret="theirs", is_default_password=True, sso_subject="subject-2"),
    ]


@pytest.mark.parametrize(("look_up", "column"), [
    ("lock_user", "username"), ("lock_profile", "username"), ("address_of_active_user", "email"),
])
def test_an_account_is_found_by_its_id(two, look_up, column):
    from app.auth import user_queries
    from app.db import pool

    with pool.connection() as conn:
        assert [getattr(user_queries, look_up)(conn, user["id"])[column] for user in two] == [user[column] for user in two]


@pytest.mark.parametrize(("look_up", "answers"), [
    ("has_working_totp", [False, True]), ("lock_totp_state", [False, True]), ("has_temporary_password", [False, True]),
    ("job_title", ["Clerk", "Mayor"]),
])
def test_what_is_known_of_an_account_is_its_own(two, look_up, answers):
    from app.auth import user_queries
    from app.db import pool

    with pool.connection() as conn:
        for user, answer in [*zip(two, answers, strict=True), *zip(two[::-1], answers[::-1], strict=True)]:
            assert getattr(user_queries, look_up)(conn, user["id"]) == answer


@pytest.mark.parametrize("look_up", ["lock_account_to_sign_in", "lock_account_to_confirm", "lock_totp_to_turn_on", "lock_totp_to_turn_off"])
def test_a_checked_password_opens_only_the_account_it_was_checked_for(two, look_up):
    from app.auth import user_queries
    from app.db import pool

    first, second = two
    with pool.connection() as conn:
        find = getattr(user_queries, look_up)
        assert find(conn, second["id"], second["password_hash"])["totp_secret"] == "theirs"
        assert find(conn, first["id"], first["password_hash"])["totp_secret"] != "theirs"
        assert find(conn, first["id"], second["password_hash"]) is None
        assert find(conn, second["id"], first["password_hash"]) is None


def test_an_account_is_found_by_its_name_address_or_outside_sign_in(two):
    from app.auth import user_queries
    from app.db import pool

    with pool.connection() as conn:
        for number, user in enumerate(two, start=1):
            assert user_queries.user_id_of(conn, user["username"]) == user["id"]
            assert user_queries.lock_holder_of_email(conn, user["email"])["id"] == user["id"]
            assert user_queries.user_of_sso_subject(conn, f"subject-{number}")["id"] == user["id"]
        assert user_queries.user_id_of(conn, "nobody") is None


def test_an_outside_sign_in_is_linked_only_to_the_account_with_that_address(api_client):
    from app.auth import user_queries
    from app.db import pool

    users = [make_user(email_verified=True) for _ in range(2)]
    with pool.connection() as conn:
        assert [user_queries.lock_unlinked_user(conn, user["email"])["id"] for user in users] == [user["id"] for user in users]
        assert user_queries.lock_unlinked_user(conn, "nobody@example.com") is None


def test_a_link_by_email_opens_the_account_it_was_sent_to(two):
    from app.auth import session_queries
    from app.db import pool

    for user in two:
        for table in ("password_reset_tokens", "email_verification_tokens"):
            sql(f"INSERT INTO {table} (token_hash, user_id, email, expires_at) VALUES (%s, %s, %s, now() + %s)",
                f"hash-{user['id']}", user["id"], user["email"], timedelta(minutes=5))
    with pool.connection() as conn:
        for user in two:
            link = f"hash-{user['id']}"
            assert session_queries.lock_reset_token(conn, link)["user_id"] == user["id"]
            assert session_queries.lock_verification_token(conn, link)["user_id"] == user["id"]
            assert session_queries.reset_token_state(conn, link)["role"] == user["role"]


def test_a_sign_in_service_has_its_own_settings(api_client):
    from app.db import pool
    from app.sign_in.sso_queries import saved_settings

    sql("DELETE FROM core_integrations")
    for name in ("first", "second"):
        sql("INSERT INTO core_integrations (provider, project_id) VALUES (%s, %s)", name, f"project of {name}")
    with pool.connection() as conn:
        assert [saved_settings(conn, name)["project_id"] for name in ("first", "second")] == ["project of first", "project of second"]
