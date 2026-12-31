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

from ..audit import record_audit
from ..credentials.crypto import encrypt_secret
from ..db import pool
from ..integrations.queries import delete_provider, forget_provider_key, lock_providers, save_provider, saved_key
from ..db.locks import AdvisoryLock
from ..db.rows import Conn
from ..credentials.saved_secrets import ask_to_replace_secrets
from ..saving.writes import NOW
from .providers import DEFAULT_MUSE_MODEL


GEMINI_KEY, META_KEY = "Gemini API key", "Meta AI API key"


def use_confirmations(confirmed: list[tuple[int, str]]) -> None:
    """Note that these confirmations (when each expires, and its id) were used, or refuse if one was used before."""
    with pool.connection() as conn, conn.transaction():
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


def release_confirmation(jti: str) -> None:
    """Nothing was done with this confirmation, so it can be used again."""
    with pool.connection() as conn:
        conn.execute("DELETE FROM ai_consumed_confirm_tokens WHERE jti = %s", (jti,))


def _lock_settings(conn: Conn) -> None:
    conn.execute("SELECT pg_advisory_xact_lock(%s)", (AdvisoryLock.AI_CONFIG_WRITE,))
    lock_providers(conn, "gemini_ai", "meta_ai")


def save_settings(gemini_key: str, meta_key: str, config: dict, username: str, summary: str) -> None:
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
        record_audit(username, "ai.configure", "ai_config", config["model"], summary, conn=conn)


def remove_keys(username: str, *, gemini: bool, meta: bool) -> None:
    with pool.connection() as conn, conn.transaction():
        _lock_settings(conn)
        ask_to_replace_secrets(
            (GEMINI_KEY, saved_key(conn, "gemini_ai") if gemini else "", ""), (META_KEY, saved_key(conn, "meta_ai") if meta else "", ""),
            also="The model, the spend cap and the external websites are kept.",
        )
        # The gemini_ai row also holds the model, spend cap and external websites, which stay.
        if meta:
            delete_provider(conn, "meta_ai")
        if gemini:
            forget_provider_key(conn, "gemini_ai")
        which = "all" if gemini and meta else "meta" if meta else "gemini"
        record_audit(username, "ai.clear_config", "ai_config", which, f"Removed AI Assistant key ({which})", conn=conn)
