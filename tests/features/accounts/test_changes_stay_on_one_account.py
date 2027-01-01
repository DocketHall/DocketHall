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


def access_token(user, name, revoked_at=None):
    sql("INSERT INTO personal_access_tokens (user_id, name, token_prefix, token_hash, expires_at, revoked_at) "
        "VALUES (%s, %s, 'dh', %s, now() + interval '1 day', %s)", user["id"], name, name, revoked_at)


def revoked_on(name):
    return sql("SELECT revoked_at::date::text FROM personal_access_tokens WHERE name = %s", name)[0]


def test_ending_one_persons_sessions_revokes_only_their_working_tokens(api_client):
    from app.auth import user_queries
    from app.db import pool

    user, someone = make_user(), make_user()
    access_token(user, "working")
    access_token(user, "revoked before", "2020-01-02T12:00:00Z")
    access_token(someone, "of someone else")
    with pool.connection() as conn:
        user_queries.end_sessions(conn, user["id"])
    assert revoked_on("working") is not None
    assert revoked_on("revoked before") == "2020-01-02"  # when it really stopped working
    assert revoked_on("of someone else") is None


def test_a_reset_link_that_was_used_stays_on_record(api_client):
    from app.auth import session_queries, user_queries
    from app.db import pool

    user = make_user()
    with pool.connection() as conn:
        session_queries.new_reset_token(conn, user["id"], user["email"], timedelta(minutes=30))
        conn.execute("UPDATE password_reset_tokens SET used_at = now()")
        user_queries.drop_reset_tokens(conn, user["id"])
    assert sql("SELECT count(*) FROM password_reset_tokens WHERE user_id = %s", user["id"])[0] == 1


def test_mail_about_the_server_goes_only_to_administrators_who_can_sign_in(api_client):
    from app.auth import user_queries
    from app.db import pool

    make_user("admin", email="Chief@example.com")
    make_user("admin", email="gone@example.com", is_active=False)
    make_user("admin", email="")
    make_user("admin_staff", email="clerk@example.com")
    with pool.connection() as conn:
        found = user_queries.admin_addresses(conn)
    assert "chief@example.com" in found
    assert not {"", "gone@example.com", "clerk@example.com"} & set(found)


def test_a_disabled_account_has_no_address_to_write_to(api_client):
    from app.auth import user_queries
    from app.db import pool

    user, disabled = make_user(), make_user(is_active=False)
    with pool.connection() as conn:
        assert user_queries.address_of_active_user(conn, user["id"])["email"] == user["email"]
        assert user_queries.address_of_active_user(conn, disabled["id"]) is None


def test_two_factor_sign_in_is_turned_on_with_the_accounts_own_secret(api_client):
    from app.auth import user_queries
    from app.db import pool

    make_user(password_hash="same", totp_secret="theirs")
    user = make_user(password_hash="same", totp_secret="mine")
    with pool.connection() as conn:
        assert user_queries.lock_totp_to_turn_on(conn, user["id"], "same")["totp_secret"] == "mine"


def test_a_microsoft_sign_in_without_an_identity_finds_nobody(api_client):
    from app.auth import user_queries
    from app.db import pool

    make_user(sso_subject="")
    linked = make_user(sso_subject="tenant:person")
    with pool.connection() as conn:
        assert user_queries.user_of_sso_subject(conn, "") is None
        assert user_queries.user_of_sso_subject(conn, "tenant:person")["id"] == linked["id"]


def test_a_disabled_account_is_not_tied_to_a_microsoft_sign_in(api_client):
    from app.auth import user_queries
    from app.db import pool

    user, disabled = make_user(), make_user(is_active=False)
    with pool.connection() as conn:
        user_queries.link_sso_subject(conn, user["id"], "tenant:user")
        user_queries.link_sso_subject(conn, disabled["id"], "tenant:disabled")
    assert sql("SELECT sso_subject FROM users WHERE id = %s", user["id"])[0] == "tenant:user"
    assert not sql("SELECT sso_subject FROM users WHERE id = %s", disabled["id"])[0]


def test_forgetting_what_one_person_dealt_with_leaves_it_for_the_others(api_client):
    from app.accounts import notification_queries
    from app.db import pool

    user, someone = make_user(), make_user()
    with pool.connection() as conn:
        for account in (user, someone):
            notification_queries.resolve(conn, account["id"], "bill:1")
        conn.execute("UPDATE user_notification_resolutions SET resolved_at = now() - interval '100 days'")
        notification_queries.forget_old_resolutions(conn, user["id"], 50)
    assert sql("SELECT array_agg(user_id) FROM user_notification_resolutions")[0] == [someone["id"]]


def test_the_newest_that_are_kept_are_counted_for_each_person(api_client):
    from app.accounts import notification_queries
    from app.db import pool

    user, someone = make_user(), make_user()
    with pool.connection() as conn:
        for account, keys in ((user, ("bill:1", "bill:2", "bill:3")), (someone, ("bill:7", "bill:8", "bill:9"))):
            for number, key in enumerate(keys):
                conn.execute("INSERT INTO user_notification_resolutions VALUES (%s, %s, now() - %s * interval '1 day')",
                             (account["id"], key, (0 if account is someone else 20) - number + 10))
        notification_queries.forget_old_resolutions(conn, user["id"], 2)
        assert notification_queries.resolved_keys(conn, user["id"], 50) == {"bill:2", "bill:3"}
        assert len(notification_queries.resolved_keys(conn, someone["id"], 50)) == 3


def test_only_a_second_factor_in_use_is_checked_after_a_restore(api_client):
    from app.auth import user_queries
    from app.db import pool

    used = make_user(totp_enabled=True, totp_secret="secret")
    make_user(totp_enabled=False, totp_secret="begun")
    make_user(totp_enabled=True, totp_secret="")
    with pool.connection() as conn:
        assert [row["username"] for row in user_queries.saved_second_factors(conn)] == [used["username"]]


def test_a_sign_in_locks_the_account_it_is_for(api_client):
    from app.auth import user_queries
    from app.db import pool

    make_user(password_hash="same")
    user = make_user(password_hash="same")
    with pool.connection() as conn:
        assert user_queries.lock_account_to_sign_in(conn, user["id"], "same")["id"] == user["id"]
