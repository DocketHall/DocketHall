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


"""Which confirmation of a password counts, for the session that asks."""

from datetime import UTC, datetime

import pytest
from fastapi import HTTPException

from tests.support.accounts import make_user, request_to
from tests.support.payments import sql


def with_cookie(token):
    from app.auth.config import SESSION_COOKIE

    return request_to(cookie=f"{SESSION_COOKIE}={token}")


def open_session(user_id, *, confirmed_ago):
    from app.auth import session_queries
    from app.db import pool

    with pool.connection() as conn:
        return session_queries.start_session(conn, user_id, signed_in_ago=confirmed_ago)


def refusal(token, *, own_connection):
    """The status a request with this session is refused with, or None when its confirmation counts."""
    from app.auth.sessions import verify_recent_reauth_for_user
    from app.db import pool

    try:
        if own_connection:
            verify_recent_reauth_for_user(with_cookie(token), {})
        else:
            with pool.connection() as conn:
                verify_recent_reauth_for_user(with_cookie(token), {}, conn=conn)
    except HTTPException as exc:
        return exc.status_code
    return None


@pytest.mark.parametrize("own_connection", [True, False])
def test_only_the_asking_session_and_only_while_it_lasts(api_client, own_connection):
    from app.auth.config import session_token_hash

    user = make_user("admin")
    fresh = open_session(user["id"], confirmed_ago=0)
    old = open_session(user["id"], confirmed_ago=3600)
    assert refusal(fresh, own_connection=own_connection) is None
    assert refusal(old, own_connection=own_connection) == 403
    assert refusal("no-such-session", own_connection=own_connection) == 403
    sql("UPDATE sessions SET expires_at = now() - interval '1 minute' WHERE token_hash = %s", session_token_hash(fresh))
    assert refusal(fresh, own_connection=own_connection) == 403


def test_a_support_token_that_was_not_signed_here_confirms_nothing(api_client, support_account):
    now = int(datetime.now(UTC).timestamp())
    assert refusal(f"ps.default.{now + 3600}.{now}.nonce.forged", own_connection=True) == 401


def test_a_support_confirmation_counts_up_to_the_last_second(api_client, support_account, monkeypatch):
    from app.auth import platform_support, sessions

    fixed = datetime.now(UTC)

    class Stopped(datetime):
        @classmethod
        def now(cls, tz=None):
            return fixed

    monkeypatch.setattr(sessions, "datetime", Stopped)
    at = int(fixed.timestamp())
    assert refusal(platform_support.issue_platform_token(auth_time=at - 600), own_connection=True) is None
    assert refusal(platform_support.issue_platform_token(auth_time=at - 601), own_connection=True) == 403
