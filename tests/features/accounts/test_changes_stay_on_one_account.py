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


"""A change made for one account or one session leaves everyone else's as it was."""

from datetime import timedelta

from tests.support.accounts import make_user
from tests.support.payments import sql

COLUMNS = (
    "is_active, role, permissions, last_login_at, totp_secret, totp_enabled, totp_last_step, password_hash, "
    "is_default_password, email_verified"
)


def everything_about(user):
    return tuple(sql(f"SELECT {COLUMNS} FROM users WHERE id = %s", user["id"]))


def test_what_signing_in_changes_stays_on_that_account(api_client):
    from app.db import pool
    from app.sign_in import account_writes

    bystander = make_user("admin_staff", totp_secret="theirs", totp_enabled=True, totp_last_step=5)
    user = make_user("read_only")
    before = everything_about(bystander)
    changes = [
        lambda conn: account_writes.record_sign_in(conn, user["id"], 9),
        lambda conn: account_writes.reuse_demo_account(conn, user["id"], "applicant", []),
        lambda conn: account_writes.save_totp_secret(conn, user["id"], "secret"),
        lambda conn: account_writes.turn_on_totp(conn, user["id"], 11),
        lambda conn: account_writes.remember_totp_step(conn, user["id"], 12),
        lambda conn: account_writes.turn_off_totp(conn, user["id"]),
        lambda conn: account_writes.reset_password_hash(conn, user["id"], "new-hash", "Another-Long-Secret-7", True),
        lambda conn: account_writes.change_password_hash(conn, user["id"], "new-hash", "newer-hash", "x"),
    ]
    for number, change in enumerate(changes):
        with pool.connection() as conn:
            change(conn)
        assert everything_about(bystander) == before, number


def test_a_password_or_address_is_changed_only_on_the_account_named(api_client):
    from app.db import pool
    from app.sign_in import account_writes

    user, other = make_user(), make_user()
    with pool.connection() as conn:
        assert account_writes.change_password_hash(conn, other["id"], user["password_hash"], "new-hash", "x") is False
        account_writes.mark_email_verified(conn, other["id"], user["email"])
        account_writes.mark_email_verified(conn, user["id"], "another@example.com")
    for account in (user, other):
        assert tuple(sql("SELECT password_hash, email_verified FROM users WHERE id = %s", account["id"])) == (
            account["password_hash"], False,
        )


def sessions_of(token):
    from app.auth.config import session_token_hash

    return sql("SELECT reauthenticated_at, expires_at FROM sessions WHERE token_hash = %s", session_token_hash(token))


def test_what_one_session_does_leaves_the_others(api_client):
    from app.auth import session_queries
    from app.db import pool

    user, someone = make_user(), make_user()
    with pool.connection() as conn:
        theirs = session_queries.start_session(conn, someone["id"], signed_in_ago=3600)
        mine = session_queries.start_session(conn, user["id"])
        spare = session_queries.start_session(conn, user["id"])
    sql("UPDATE sessions SET expires_at = now() + interval '1 minute'")
    before = tuple(sessions_of(theirs))

    with pool.connection() as conn:
        session_queries.mark_reauthenticated(conn, mine)
        session_queries.extend_session(conn, mine)
    assert tuple(sessions_of(theirs)) == before

    with pool.connection() as conn:
        session_queries.end_other_sessions(conn, user["id"], mine)
    assert sessions_of(spare) is None
    assert sessions_of(mine) is not None and sessions_of(theirs) is not None


def test_a_new_reset_link_replaces_only_that_persons_links(api_client):
    from app.auth import session_queries
    from app.db import pool

    user, someone = make_user(), make_user()
    with pool.connection() as conn:
        for account in (someone, user):
            session_queries.new_reset_token(conn, account["id"], account["email"], timedelta(minutes=30))
    assert sql("SELECT count(*) FROM password_reset_tokens WHERE user_id = %s", someone["id"])[0] == 1


def test_a_sign_in_on_its_way_to_microsoft_is_taken_only_by_its_own_state(api_client):
    from app.auth import session_queries
    from app.db import pool

    with pool.connection() as conn:
        for name in ("first", "second"):
            session_queries.save_oidc_state(conn, name, f"nonce-{name}", "verifier", "/app", 600)
        assert session_queries.take_oidc_state(conn, "unknown", 600) is None
        assert session_queries.take_oidc_state(conn, "second", 600)["nonce"] == "nonce-second"
        assert session_queries.take_oidc_state(conn, "first", 600)["nonce"] == "nonce-first"


def test_ending_one_persons_reset_links_leaves_those_of_others(api_client):
    from app.auth import user_queries
    from app.auth import session_queries
    from app.db import pool

    user, someone = make_user(), make_user()
    with pool.connection() as conn:
        for account in (user, someone):
            session_queries.new_reset_token(conn, account["id"], account["email"], timedelta(minutes=30))
        user_queries.drop_reset_tokens(conn, user["id"])
    assert sql("SELECT array_agg(user_id) FROM password_reset_tokens")[0] == [someone["id"]]
