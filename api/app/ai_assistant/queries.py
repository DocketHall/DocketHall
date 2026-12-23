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

"""The assistant's own tables, and the settings it keeps with the outside services."""

from fastapi import HTTPException
from psycopg.types.json import Jsonb

from ..crypto import encrypt_secret
from ..db import pool
from ..integration_queries import delete_provider, forget_provider_key, save_provider
from ..locks import AdvisoryLock
from ..rows import Conn
from ..writes import NOW
from .providers import DEFAULT_MUSE_MODEL, ensure_ai_daily_usage_table


def _ensure_ai_consumed_tokens_table(conn: Conn) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS ai_consumed_confirm_tokens (
            jti TEXT PRIMARY KEY,
            expires_at TIMESTAMPTZ NOT NULL
        );
        CREATE INDEX IF NOT EXISTS ai_consumed_confirm_tokens_exp_idx
            ON ai_consumed_confirm_tokens (expires_at);
        """
    )


def ensure_ai_assistant_schema() -> None:
    """Ensure AI assistant database tables exist."""
    with pool.connection() as conn:
        ensure_ai_daily_usage_table(conn)
        _ensure_ai_consumed_tokens_table(conn)


def use_confirmations(confirmed: list[tuple[int, str]]) -> None:
    """Note that these confirmations (when each expires, and its id) were used, or refuse if one was used before."""
    with pool.connection() as conn, conn.transaction():
        _ensure_ai_consumed_tokens_table(conn)
        conn.execute("DELETE FROM ai_consumed_confirm_tokens WHERE expires_at < now()")
        for exp, jti in confirmed:
            inserted = conn.execute(
                "INSERT INTO ai_consumed_confirm_tokens (jti, expires_at) "
                "VALUES (%s, to_timestamp(%s)) ON CONFLICT (jti) DO NOTHING RETURNING jti",
                (jti, exp),
            ).fetchone()
            if not inserted:
                raise HTTPException(
                    status_code=409,
                    detail="Confirmation token has already been used. Please re-run the AI command to confirm again.",
                )


def _lock_settings(conn: Conn) -> None:
    conn.execute("SELECT pg_advisory_xact_lock(%s)", (AdvisoryLock.AI_CONFIG_WRITE,))
    conn.execute("SELECT 1 FROM core_integrations WHERE provider IN ('gemini_ai', 'meta_ai') FOR UPDATE")


def save_settings(gemini_key: str, meta_key: str, config: dict, username: str) -> None:
    """Save the settings and the keys the city typed. A key set on the server is passed as empty, and is not stored."""
    checked = {"validated_at": NOW, "last_status": "ok", "updated_by": username}
    stored_meta_key = encrypt_secret(meta_key)
    with pool.connection() as conn, conn.transaction():
        _lock_settings(conn)
        save_provider(conn, "gemini_ai", {
            "enabled": True, "api_key": encrypt_secret(gemini_key), "config": Jsonb(config), **checked,
        })
        if stored_meta_key:
            save_provider(conn, "meta_ai", {
                "enabled": True, "api_key": stored_meta_key, "config": Jsonb({"model": DEFAULT_MUSE_MODEL}), **checked,
            })


def remove_keys(*, gemini: bool, meta: bool) -> None:
    with pool.connection() as conn, conn.transaction():
        _lock_settings(conn)
        # The gemini_ai row also holds the model, spend cap and external websites, which stay.
        if meta:
            delete_provider(conn, "meta_ai")
        if gemini:
            forget_provider_key(conn, "gemini_ai")
