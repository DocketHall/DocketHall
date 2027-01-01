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

"""The SQL on people who signed up for email alerts, and on the links that confirm it."""
from __future__ import annotations

from datetime import datetime

from ..db.rows import Conn, Row, returned_row

# ------------------------------------------------------------------ who is signed up


def count_reached(conn: Conn, topic: str, *, by_email: bool, by_text: bool) -> int:
    """How many active subscribers of a topic can be told in one of these ways."""
    return returned_row(conn.execute(
        "SELECT COUNT(*) AS n FROM public_subscriptions WHERE topic = %s AND is_active = TRUE "
        "AND (%s OR (%s AND sms_enabled AND BTRIM(phone) <> ''))",
        (topic, by_email, by_text),
    ))["n"]


def subscribers_to_alert(conn: Conn, topic: str) -> list[Row]:
    return conn.execute(
        "SELECT email, token, phone, sms_enabled FROM public_subscriptions WHERE topic = %s AND is_active = TRUE",
        (topic,),
    ).fetchall()


def bulletin_readers(conn: Conn, topic: str) -> list[Row]:
    """The address and unsubscribe token of each active subscriber of a topic."""
    return conn.execute(
        "SELECT email, token FROM public_subscriptions WHERE topic = %s AND is_active = TRUE", (topic,)
    ).fetchall()


def bulletin_readers_of_any_topic(conn: Conn) -> list[Row]:
    return conn.execute(
        "SELECT DISTINCT ON (email) email, token FROM public_subscriptions WHERE is_active = TRUE ORDER BY email, id DESC"
    ).fetchall()


def digest_readers(conn: Conn, topic: str) -> list[Row]:
    return conn.execute(
        "SELECT BTRIM(email) AS email, token FROM public_subscriptions "
        "WHERE topic = %s AND is_active = TRUE ORDER BY id",
        (topic,),
    ).fetchall()


def digest_readers_of_any_topic(conn: Conn) -> list[Row]:
    return conn.execute(
        "SELECT DISTINCT ON (LOWER(BTRIM(email))) BTRIM(email) AS email, token FROM public_subscriptions "
        "WHERE is_active = TRUE ORDER BY LOWER(BTRIM(email)), id DESC"
    ).fetchall()


def active_by_topic(conn: Conn) -> dict[str, int]:
    rows = conn.execute(
        "SELECT topic, COUNT(*) AS n FROM public_subscriptions WHERE is_active = TRUE GROUP BY topic"
    ).fetchall()
    return {row["topic"]: int(row["n"]) for row in rows}


def count_active_addresses(conn: Conn) -> int:
    return int(returned_row(conn.execute(
        "SELECT COUNT(DISTINCT LOWER(BTRIM(email))) FROM public_subscriptions WHERE is_active = TRUE"
    ))[0])


def count_subscriptions(conn: Conn) -> int:
    """All of them, also those that are not active."""
    return int(returned_row(conn.execute("SELECT COUNT(*) FROM public_subscriptions"))[0])


def list_subscriptions(conn: Conn, limit: int, offset: int) -> list[Row]:
    return conn.execute(
        "SELECT id, email, topic, is_active, unsubscribed_at IS NOT NULL AS unsubscribed, created_at "
        "FROM public_subscriptions ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s",
        (limit, offset),
    ).fetchall()


def active_topics_of(conn: Conn, email: str, limit: int, offset: int) -> list[Row]:
    return conn.execute(
        "SELECT topic, created_at FROM public_subscriptions "
        "WHERE LOWER(email) = LOWER(%s) AND is_active = TRUE ORDER BY topic, id LIMIT %s OFFSET %s",
        (email, limit, offset),
    ).fetchall()


def addresses_on_topic(conn: Conn, topic: str) -> list[str]:
    """Every address on the list, also those that unsubscribed or never confirmed."""
    rows = conn.execute("SELECT email FROM public_subscriptions WHERE topic = %s", (topic,)).fetchall()
    return [row["email"] for row in rows]


# ------------------------------------------------------------------ signing up and stopping


def drop_unconfirmed(conn: Conn, link_hours: int) -> None:
    """Forget sign-ups that nobody confirmed while their link worked. Those who unsubscribed are kept."""
    conn.execute(
        "DELETE FROM public_subscriptions s WHERE NOT is_active AND unsubscribed_at IS NULL "
        "AND created_at < now() - make_interval(hours => %s) "
        "AND NOT EXISTS (SELECT 1 FROM subscription_confirm_tokens c WHERE c.subscription_id = s.id AND c.expires_at > now())",
        (link_hours,),
    )


def save_unconfirmed(conn: Conn, email: str, topic: str, token: str, phone: str, sms_enabled: bool) -> Row:
    """Add a subscription that is not active yet. One that is there already keeps its token and stays as it is."""
    return returned_row(conn.execute(
        "INSERT INTO public_subscriptions (email, topic, token, is_active, phone, sms_enabled) "
        "VALUES (%s, %s, %s, FALSE, %s, %s) "
        "ON CONFLICT (email, topic) DO UPDATE SET created_at = "  # asking again starts the time to confirm again
        "CASE WHEN public_subscriptions.is_active THEN public_subscriptions.created_at ELSE now() END "
        "RETURNING id, token, is_active",
        (email, topic, token, phone, sms_enabled),
    ))


def add_imported(conn: Conn, email: str, topic: str, token: str) -> None:
    """Add an active subscription, unless the address is on the list already."""
    conn.execute(
        "INSERT INTO public_subscriptions (email, topic, token, is_active) VALUES (%s, %s, %s, TRUE) "
        "ON CONFLICT (email, topic) DO NOTHING",
        (email, topic, token),
    )


def drop_expired_confirm_tokens(conn: Conn, now: datetime) -> None:
    conn.execute("DELETE FROM subscription_confirm_tokens WHERE expires_at < %s", (now,))


def add_confirm_token(conn: Conn, token_hash: str, subscription_id: int, expires_at: datetime) -> None:
    conn.execute(
        "INSERT INTO subscription_confirm_tokens (token_hash, subscription_id, expires_at) VALUES (%s, %s, %s)",
        (token_hash, subscription_id, expires_at),
    )


def subscriptions_to_confirm(conn: Conn, token_hash: str) -> list[Row]:
    return conn.execute(
        "SELECT s.email, s.topic FROM subscription_confirm_tokens c "
        "JOIN public_subscriptions s ON s.id = c.subscription_id "
        "WHERE c.token_hash = %s AND c.expires_at > now() ORDER BY s.id",
        (token_hash,),
    ).fetchall()


def confirm_subscriptions(conn: Conn, token_hash: str) -> list[Row]:
    """Use up a confirmation link and start what it was for. Nothing starts if the link has expired."""
    return conn.execute(
        "WITH used AS (DELETE FROM subscription_confirm_tokens WHERE token_hash = %s RETURNING subscription_id, expires_at) "
        "UPDATE public_subscriptions s SET is_active = TRUE, unsubscribed_at = NULL FROM used "
        "WHERE s.id = used.subscription_id AND used.expires_at > now() RETURNING s.email, s.topic",
        (token_hash,),
    ).fetchall()


def subscription_of_token(conn: Conn, token: str) -> Row | None:
    return conn.execute(
        "SELECT email, topic, is_active FROM public_subscriptions WHERE token = %s", (token,)
    ).fetchone()


def unsubscribe(conn: Conn, token: str) -> Row | None:
    return conn.execute(
        "UPDATE public_subscriptions SET is_active = FALSE, unsubscribed_at = now() WHERE token = %s RETURNING email, topic, id",
        (token,),
    ).fetchone()


def drop_confirm_tokens(conn: Conn, subscription_id: int) -> None:
    conn.execute("DELETE FROM subscription_confirm_tokens WHERE subscription_id = %s", (subscription_id,))


def delete_subscription(conn: Conn, subscription_id: int) -> Row | None:
    return conn.execute(
        "DELETE FROM public_subscriptions WHERE id = %s RETURNING id, email, topic", (subscription_id,)
    ).fetchone()
