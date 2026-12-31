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

"""Outgoing email: the server it goes through, the city's saved settings and the test message."""
import logging

from fastapi import APIRouter, Depends, HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from ..values.bounded_types import Email
from ..messages import email_layout, mail_server
from ..site_settings.queries import load_site_settings
from ..audit import record_audit
from ..auth.config import require_not_demo_mode
from ..auth.sessions import require_admin, require_infra_admin, require_recent_reauth
from ..credentials.crypto import decrypt_secret, encrypt_secret
from ..db import pool
from ..env import is_managed_hosting, read_env_or_file, settings as env_settings
from ..db.rows import Conn
from .email_lists import parse_and_validate_email_list
from .queries import saved_key
from ..credentials.saved_secrets import ask_to_replace_secrets, require_new_secret
from .answers import EmailConfigOut, TestEmailSentOut


router = APIRouter()
logger = logging.getLogger(__name__)


def apply_server_mail_settings(conn: Conn) -> None:
    """Set up email from the server's settings. Managed hosting always uses those; elsewhere a city's own come first."""
    smtp_email = env_settings.smtp_sender_email.strip()
    smtp_pass = read_env_or_file("SMTP_PASSWORD")
    smtp_user = env_settings.smtp_username.strip()
    if smtp_email and smtp_pass:
        smtp_host = env_settings.smtp_host.strip() or "smtp.gmail.com"
        try:
            smtp_port = env_settings.smtp_port
        except ValueError:
            smtp_port = 587
        cfg_seed: dict = {"smtp_host": smtp_host, "smtp_port": smtp_port}
        if smtp_user:
            cfg_seed["smtp_username"] = smtp_user
        conflict_clause = (
            "ON CONFLICT (provider) DO UPDATE SET enabled = TRUE, api_key = EXCLUDED.api_key, "
            "project_id = EXCLUDED.project_id, config = EXCLUDED.config, "
            "last_status = 'Managed by environment', updated_by = 'system', updated_at = now()"
            if is_managed_hosting()
            else "ON CONFLICT (provider) DO NOTHING"
        )
        conn.execute(
            "INSERT INTO core_integrations "
            "(provider, enabled, api_key, project_id, config, last_status, updated_by, updated_at) "
            "VALUES ('gmail_smtp', TRUE, %s, %s, %s, 'Seeded from environment', 'system', now()) "
            + conflict_clause,
            (encrypt_secret(smtp_pass), smtp_email, Jsonb(cfg_seed)),
        )


def load_email_state(conn: Conn) -> dict:
    row = conn.execute(
        "SELECT enabled, api_key, project_id, config, validated_at, last_status, updated_by, updated_at "
        "FROM core_integrations WHERE provider = 'gmail_smtp'"
    ).fetchone()
    if not row:
        return {
            "provider": "gmail_smtp",
            "enabled": False,
            "configured": False,
            "smtp_host": "smtp.gmail.com",
            "smtp_port": 587,
            "smtp_username": "",
            "sender_email": "",
            "has_password": False,
            "password_masked": "",
            "validated_at": None,
            "last_status": "",
            "updated_by": "",
            "updated_at": None,
        }
    cfg = row["config"] if isinstance(row["config"], dict) else {}
    plain_pw = decrypt_secret(row["api_key"] or "")
    return {
        "provider": "gmail_smtp",
        "enabled": bool(row["enabled"]),
        # True only when a message would actually be sent.
        "configured": bool(row["enabled"] and plain_pw.strip() and (row["project_id"] or "").strip()),
        "smtp_host": (cfg.get("smtp_host") or "smtp.gmail.com").strip(),
        "smtp_port": int(cfg.get("smtp_port") or 587),
        "smtp_username": (cfg.get("smtp_username") or "").strip(),
        "sender_email": row["project_id"] or "",
        "has_password": bool(plain_pw.strip()),
        "password_masked": "••••••••" if plain_pw else "",
        "validated_at": row["validated_at"].isoformat() if row["validated_at"] else None,
        "last_status": row["last_status"] or "",
        "updated_by": row["updated_by"] or "",
        "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
    }


class EmailConfigIn(BaseModel):
    smtp_host: str | None = Field(None, max_length=255)
    smtp_port: int | None = Field(None, ge=1, le=65535)
    smtp_username: str | None = Field(None, max_length=254)
    sender_email: Email | None = None
    app_password: str | None = Field(None, max_length=512)
    enabled: bool | None = None


class EmailTestIn(BaseModel):
    to_email: str = Field("", max_length=2000)


@router.get("/email", response_model=EmailConfigOut, response_model_exclude_unset=True)
def get_email_config(user: dict = Depends(require_admin)):
    with pool.connection() as conn:
        state = load_email_state(conn)
    if is_managed_hosting() and not user.get("is_platform_support"):
        return {
            "provider": "gmail_smtp",
            "managed": True,
            "enabled": state["enabled"],
            "configured": state["configured"],
            "has_password": state["has_password"],
        }
    return state


def _smtp_destination(cfg: dict) -> tuple[str, int, str]:
    return (
        (cfg.get("smtp_host") or "smtp.gmail.com").strip().lower(),
        int(cfg.get("smtp_port") or 587),
        (cfg.get("smtp_username") or "").strip(),
    )


@router.put("/email", response_model=EmailConfigOut, response_model_exclude_unset=True)
def update_email_config(
    body: EmailConfigIn,
    admin: dict = Depends(require_infra_admin),
    _reauth: dict = Depends(require_recent_reauth),
):
    require_not_demo_mode("Modifying outgoing email configuration")
    with pool.connection() as conn:
        existing = conn.execute(
            "SELECT enabled, api_key, project_id, config FROM core_integrations WHERE provider = 'gmail_smtp'"
        ).fetchone()

    cur_enabled = bool(existing["enabled"]) if existing else False
    cur_pw = decrypt_secret((existing["api_key"] or "") if existing else "")
    cur_sender = (existing["project_id"] or "") if existing else ""
    cur_cfg = dict(existing["config"]) if (existing and isinstance(existing["config"], dict)) else {}
    cur_destination = _smtp_destination(cur_cfg)

    new_sender = cur_sender if body.sender_email is None else body.sender_email
    new_pw = cur_pw if (body.app_password is None or not body.app_password.strip()) else body.app_password.replace(" ", "").strip()
    new_enabled = cur_enabled if body.enabled is None else bool(body.enabled)

    if body.smtp_host is not None:
        raw_host = body.smtp_host.strip() or "smtp.gmail.com"
        try:
            cur_cfg["smtp_host"] = mail_server.validate_smtp_host(raw_host, resolve_dns=True)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    if body.smtp_port is not None:
        cur_cfg["smtp_port"] = max(1, min(65535, int(body.smtp_port)))
    if body.smtp_username is not None:
        cur_cfg["smtp_username"] = body.smtp_username.strip()
    require_new_secret(
        cur_pw, bool((body.app_password or "").strip()), cur_destination, _smtp_destination(cur_cfg),
        "You changed the SMTP server, port, or username. Enter the SMTP password again so the saved one is not sent to a different server.",
    )

    if new_enabled and (not new_sender or not new_pw):
        raise HTTPException(status_code=400, detail="Sender email and SMTP password/app password are required to enable email notifications")

    ask_to_replace_secrets(("SMTP password", cur_pw, new_pw))
    with pool.connection() as conn:
        conn.execute(
            """
            INSERT INTO core_integrations
                (provider, enabled, api_key, project_id, config, last_status, updated_by, updated_at)
            VALUES ('gmail_smtp', %s, %s, %s, %s, 'Saved', %s, now())
            ON CONFLICT (provider) DO UPDATE SET
                enabled = EXCLUDED.enabled,
                api_key = EXCLUDED.api_key,
                project_id = EXCLUDED.project_id,
                config = EXCLUDED.config,
                last_status = 'Saved',
                updated_by = EXCLUDED.updated_by,
                updated_at = now()
            """,
            (new_enabled, encrypt_secret(new_pw), new_sender, Jsonb(cur_cfg), admin["username"]),
        )
        state = load_email_state(conn)
        record_audit(
            admin["username"],
            "integrations.email_updated",
            "core_integrations",
            "gmail_smtp",
            f"Updated SMTP email integration (enabled={new_enabled})",
            conn=conn,
        )
    return state


@router.post("/email/test", response_model=TestEmailSentOut, response_model_exclude_unset=True)
def test_email_config(body: EmailTestIn, admin: dict = Depends(require_infra_admin)):
    require_not_demo_mode("Testing outgoing email configuration")
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT api_key, project_id, config FROM core_integrations WHERE provider = 'gmail_smtp'"
        ).fetchone()
        branding = load_site_settings(conn)
    if not row or not (row["api_key"] or "").strip() or not (row["project_id"] or "").strip():
        raise HTTPException(status_code=400, detail="Save your Sender Email and SMTP Password first")

    app_pw = decrypt_secret(row["api_key"].strip())
    sender = row["project_id"].strip()
    cfg = row["config"] if isinstance(row["config"], dict) else {}
    smtp_host = (cfg.get("smtp_host") or "smtp.gmail.com").strip()
    smtp_port = int(cfg.get("smtp_port") or 587)
    smtp_user = (cfg.get("smtp_username") or "").strip()
    recipients = parse_and_validate_email_list(body.to_email, field_label="Test recipient email")
    if not recipients:
        raise HTTPException(status_code=400, detail="Enter a test recipient email address")

    test_body = "This test email confirms that your outgoing email settings work."
    test_html = email_layout.render_email_html(
        test_body,
        subject="Test email",
        branding=branding,
        base_url=email_layout.resolve_email_base_url(),
    )
    sender_name = " ".join(str((branding or {}).get("city_title") or "").split())
    try:
        mail_server.send_smtp_mail(
            smtp_host,
            smtp_port,
            sender,
            app_pw,
            recipients,
            "Test email",
            test_body,
            html_body=test_html,
            sender_name=sender_name,
            smtp_username=smtp_user,
        )
        msg = f"Test email sent to {', '.join(recipients)}."
        with pool.connection() as conn:
            conn.execute(
                "UPDATE core_integrations SET validated_at = now(), last_status = %s, updated_by = %s, updated_at = now() "
                "WHERE provider = 'gmail_smtp'",
                (msg, admin["username"]),
            )
            state = load_email_state(conn)
            record_audit(
                admin["username"],
                "integrations.email_tested",
                "core_integrations",
                "gmail_smtp",
                f"SMTP test succeeded (recipients={len(recipients)})",
                conn=conn,
            )
        return {"ok": True, "message": msg, "config": state}
    except Exception as exc:
        logger.warning("SMTP test email failed", exc_info=True)
        err_msg = "SMTP test failed"
        with pool.connection() as conn:
            conn.execute(
                "UPDATE core_integrations SET last_status = %s, updated_by = %s, updated_at = now() "
                "WHERE provider = 'gmail_smtp'",
                (err_msg, admin["username"]),
            )
            record_audit(
                admin["username"],
                "integrations.email_test_failed",
                "core_integrations",
                "gmail_smtp",
                f"SMTP test failed (recipients={len(recipients)})",
                conn=conn,
            )
        raise HTTPException(status_code=400, detail="SMTP test failed. Check server logs or SMTP settings.") from exc


@router.delete("/email", response_model=EmailConfigOut, response_model_exclude_unset=True)
def delete_email_config(
    admin: dict = Depends(require_infra_admin),
    _reauth: dict = Depends(require_recent_reauth),
):
    require_not_demo_mode("Removing outgoing email configuration")
    with pool.connection() as conn:
        ask_to_replace_secrets(
            ("SMTP password", saved_key(conn, "gmail_smtp"), ""),
            also="All email from the site stops, and the server and sender are removed too.",
        )
        conn.execute("DELETE FROM core_integrations WHERE provider = 'gmail_smtp'")
        state = load_email_state(conn)
        record_audit(
            admin["username"],
            "integrations.email_deleted",
            "core_integrations",
            "gmail_smtp",
            "Deleted SMTP email integration",
            conn=conn,
        )
    return state
