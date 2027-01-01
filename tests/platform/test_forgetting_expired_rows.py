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

"""Rows that are dropped once they expire. One dropped early would sign people out, lose a message or let a code work twice."""

import time

import pytest

from tests.support.outbox import deliver
from tests.support.payments import make_reservation, sql, uid


@pytest.fixture(autouse=True)
def _started(api_client):
    """The database is ready."""


def names(query) -> set[str]:
    return set(sql(query)[0] or [])


def start_again():
    """What every start of the server does to a city that is already set up."""
    from app.setup.startup import bootstrap_tenant_schema

    bootstrap_tenant_schema("default", "public")


def test_a_start_ends_only_the_sessions_that_expired():
    admin = sql("SELECT id FROM users WHERE username = 'admin'")[0]
    for name, ends in (("over", "-1 minute"), ("open", "1 minute")):
        sql("INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (%s, %s, now() + %s::interval)", name, admin, ends)
    start_again()
    assert names("SELECT array_agg(token_hash) FROM sessions") & {"over", "open"} == {"open"}


def test_a_signed_out_support_session_is_remembered_until_it_expires():
    from app.auth.platform_support import forget_expired_tokens

    for name, ends in (("over", "-1 minute"), ("still valid", "1 minute")):
        sql("INSERT INTO public.revoked_platform_tokens VALUES (%s, now() + %s::interval)", name, ends)
    forget_expired_tokens()
    assert names("SELECT array_agg(token_hash) FROM public.revoked_platform_tokens") == {"still valid"}


def test_a_used_assistant_confirmation_is_remembered_until_it_expires():
    from app.ai_assistant.queries import use_confirmations
    from app.refusals import Refusal

    soon = int(time.time()) + 60
    sql("INSERT INTO ai_consumed_confirm_tokens (jti, expires_at) VALUES ('over', now() - interval '1 minute')")
    use_confirmations([(soon, "first")])
    use_confirmations([(soon, "second")])
    assert names("SELECT array_agg(jti) FROM ai_consumed_confirm_tokens") == {"first", "second"}
    with pytest.raises(Refusal):
        use_confirmations([(soon, "first")])


def test_only_failed_messages_older_than_a_month_are_dropped(monkeypatch):
    from app.messages import outbox

    monkeypatch.setattr(outbox, "_send_next", lambda: False)

    def message(name, status, made):
        sql("INSERT INTO core_outbox (kind, label, payload, status, created_at, expires_at) "
            "VALUES ('email', %s, 'x', %s, now() - %s::interval, now() + interval '1 day')", name, status, made)

    message("failed long ago", "failed", "30 days 1 minute")
    message("failed", "failed", "30 days -1 minute")
    message("still trying", "pending", "60 days")
    deliver()
    assert names("SELECT array_agg(label) FROM core_outbox") == {"failed", "still trying"}


def test_only_unconfirmed_reservations_past_their_time_are_dropped():
    from app.db import pool
    from app.modules.reservations.queries import delete_expired_requests

    made = {}
    for name, status, ends in (("late", "unconfirmed", "-1 minute"), ("in time", "unconfirmed", "1 minute"),
                               ("pending", "pending", "-1 minute"), ("approved", "approved", "-1 minute")):
        made[name] = make_reservation(status=status)["id"]
        sql("UPDATE facility_reservations SET confirm_expires_at = now() + %s::interval WHERE id = %s", ends, made[name])
    with pool.connection() as conn:
        delete_expired_requests(conn)
    left = set(sql("SELECT array_agg(id) FROM facility_reservations")[0])
    assert {name for name, number in made.items() if number not in left} == {"late"}


def test_a_sign_in_that_never_came_back_is_forgotten():
    from app.auth.session_queries import save_oidc_state
    from app.db import pool

    for age in (601, 590):
        sql("INSERT INTO oidc_states (state, nonce, verifier, next_url, created_at) "
            "VALUES (%s, 'n', 'v', '', now() - make_interval(secs => %s))", f"{age} {uid()}", age)
    with pool.connection() as conn:
        save_oidc_state(conn, "new", "n", "v", "", 600)
    assert {s.split()[0] for s in names("SELECT array_agg(state) FROM oidc_states")} == {"590", "new"}


def test_the_daily_work_forgets_expired_support_sessions_once_for_all_cities(monkeypatch):
    from app import background

    monkeypatch.setattr(background, "_in_each_city", lambda *_: None)
    sql("INSERT INTO public.revoked_platform_tokens VALUES ('over', now() - interval '1 minute')")
    background.run_daily_jobs_for_all_tenants()
    assert sql("SELECT count(*) FROM public.revoked_platform_tokens WHERE token_hash = 'over'") == (0,)
