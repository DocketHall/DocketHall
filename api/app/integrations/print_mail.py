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

"""The company that prints and mails letters, and its settings."""
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from ..other_sites import external_search
from ..audit import record_audit
from ..auth.config import require_not_demo_mode
from ..auth.sessions import require_admin, require_infra_admin, require_recent_reauth
from ..credentials.crypto import decrypt_config_secrets, decrypt_secret, encrypt_config_secrets, encrypt_secret
from ..db import pool
from ..env import is_managed_hosting, settings as env_settings
from ..db.rows import Conn
from ..credentials.key_masks import mask_key
from ..credentials.saved_secrets import ask_to_replace_secrets, require_new_secret
from .answers import PrintMailConfigOut


router = APIRouter()


class PrintMailConfigIn(BaseModel):
    enabled: bool | None = None
    vendor: str | None = Field(None, max_length=64)
    api_url: str | None = Field(None, max_length=2048)
    api_key: str | None = Field(None, max_length=512)
    webhook_secret: str | None = Field(None, max_length=512)
    from_name: str | None = Field(None, max_length=160)
    from_address_line1: str | None = Field(None, max_length=200)
    from_city: str | None = Field(None, max_length=100)
    from_state: str | None = Field(None, max_length=32)
    from_zip: str | None = Field(None, max_length=32)
    address_placement: str | None = Field(None, max_length=64)
    color: bool | None = None


_PRINT_VENDOR_DEFAULT_URLS = {
    "lob": "https://api.lob.com/v1/letters",
    "postgrid": "https://api.postgrid.com/print-mail/v1/letters",
}


def _load_print_mail_state(conn: Conn) -> dict:
    row = conn.execute(
        "SELECT enabled, api_key, config, last_status, updated_by, updated_at "
        "FROM core_integrations WHERE provider = 'print_mail'"
    ).fetchone()
    if not row:
        return {
            "provider": "print_mail",
            "enabled": False,
            "vendor": "lob",
            "api_url": "https://api.lob.com/v1/letters",
            "has_api_key": False,
            "api_key_masked": "",
            "has_webhook_secret": False,
            "webhook_secret_masked": "",
            "from_name": "",
            "from_address_line1": "",
            "from_city": "",
            "from_state": "",
            "from_zip": "",
            "address_placement": "insert_blank_page",
            "color": False,
            "last_status": "",
            "updated_by": "",
            "updated_at": None,
        }
    cfg = decrypt_config_secrets(row["config"] if isinstance(row["config"], dict) else {}, ("webhook_secret",))
    plain_key = decrypt_secret(row["api_key"] or "")
    return {
        "provider": "print_mail",
        "enabled": bool(row["enabled"]),
        "vendor": (cfg.get("vendor") or "lob").strip(),
        "api_url": (cfg.get("api_url") or "https://api.lob.com/v1/letters").strip(),
        "has_api_key": bool(plain_key.strip()),
        "api_key_masked": mask_key(plain_key),
        "has_webhook_secret": bool((cfg.get("webhook_secret") or "").strip()),
        "webhook_secret_masked": mask_key(cfg.get("webhook_secret") or ""),
        "from_name": (cfg.get("from_name") or "").strip(),
        "from_address_line1": (cfg.get("from_address_line1") or "").strip(),
        "from_city": (cfg.get("from_city") or "").strip(),
        "from_state": (cfg.get("from_state") or "").strip(),
        "from_zip": (cfg.get("from_zip") or "").strip(),
        "address_placement": (cfg.get("address_placement") or "insert_blank_page").strip(),
        "color": bool(cfg.get("color", False)),
        "last_status": row["last_status"] or "",
        "updated_by": row["updated_by"] or "",
        "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
    }


@router.get("/print-mail", response_model=PrintMailConfigOut, response_model_exclude_unset=True)
def get_print_mail_config(user: dict = Depends(require_admin)):
    with pool.connection() as conn:
        state = _load_print_mail_state(conn)
    if is_managed_hosting() and not user.get("is_platform_support"):
        return {
            "provider": "print_mail",
            "managed": True,
            "enabled": state["enabled"],
            "has_api_key": state["has_api_key"],
        }
    return state


def _print_mail_destination(cfg: dict) -> tuple[str, str, str, int | None]:
    vendor = (cfg.get("vendor") or "lob").strip().lower()
    url = urlparse(str(cfg.get("api_url") or _PRINT_VENDOR_DEFAULT_URLS.get(vendor, "")).strip())
    scheme = url.scheme.lower()
    return vendor, scheme, (url.hostname or "").lower(), url.port or {"https": 443, "http": 80}.get(scheme)


_VENDOR_ALLOWED_HOSTS = {
    "lob": {"api.lob.com"},
    "postgrid": {"api.postgrid.com"},
}


def _checked_api_url(raw_api_url: str, vendor: str) -> str:
    """Refuse an address that the key must not be sent to."""
    parsed_url = urlparse(raw_api_url)
    allow_http = env_settings.allow_insecure_http_webhooks
    if parsed_url.scheme != "https" and not (allow_http and parsed_url.scheme == "http"):
        raise HTTPException(status_code=400, detail="Print & Mail API URL must use https://")
    if vendor in _VENDOR_ALLOWED_HOSTS:
        host = (parsed_url.hostname or "").strip().lower()
        if host not in _VENDOR_ALLOWED_HOSTS[vendor]:
            raise HTTPException(
                status_code=400,
                detail=f"API URL host must match official {vendor} endpoint ({', '.join(sorted(_VENDOR_ALLOWED_HOSTS[vendor]))})",
            )
    try:
        return external_search.validate_public_url(raw_api_url, resolve_dns=True)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _apply_api_url(cfg: dict, api_url: str | None, vendor: str) -> None:
    if api_url is not None:
        raw_api_url = api_url.strip()
        if raw_api_url:
            raw_api_url = _checked_api_url(raw_api_url, vendor)
        cfg["api_url"] = raw_api_url or _PRINT_VENDOR_DEFAULT_URLS.get(vendor, "https://api.lob.com/v1/letters")
    elif vendor in _VENDOR_ALLOWED_HOSTS:
        # A vendor chosen without its address: none was saved, or the saved one belongs to another company.
        parsed_cur = urlparse(str(cfg.get("api_url") or "").strip())
        if (parsed_cur.hostname or "").strip().lower() not in _VENDOR_ALLOWED_HOSTS[vendor]:
            cfg["api_url"] = _PRINT_VENDOR_DEFAULT_URLS[vendor]


def _apply_letter_settings(cfg: dict, body: PrintMailConfigIn) -> None:
    """The return address, the layout and the webhook secret, where they were sent."""
    for fld in ("from_name", "from_address_line1", "from_city", "from_state", "from_zip"):
        val = getattr(body, fld)
        if val is not None:
            cfg[fld] = val.strip()
    if body.address_placement is not None:
        ap = body.address_placement.strip()
        cfg["address_placement"] = ap if ap in ("insert_blank_page", "top_first_page") else "insert_blank_page"
    if body.color is not None:
        cfg["color"] = bool(body.color)
    if body.webhook_secret is not None and body.webhook_secret.strip():
        cfg["webhook_secret"] = body.webhook_secret.strip()


def _require_own_webhook_url(cfg: dict) -> None:
    host = (urlparse(str(cfg.get("api_url") or "")).hostname or "").lower()
    if not host or any(host in hosts for hosts in _VENDOR_ALLOWED_HOSTS.values()):
        raise HTTPException(status_code=400, detail="Enter the API endpoint URL of your print-mail webhook")


_KEY, _WEBHOOK_SECRET = "Print & Mail API key", "Print & Mail webhook secret"


def _require_ready_to_mail(key: str, cfg: dict) -> None:
    if not key:
        raise HTTPException(status_code=400, detail="Print & Mail API key is required to enable automated mailing")
    if not (cfg.get("from_address_line1") and cfg.get("from_city") and cfg.get("from_state") and cfg.get("from_zip")):
        raise HTTPException(status_code=400, detail="Return street address, city, state, and ZIP are required")


def _saved_print_mail() -> tuple[bool, str, dict]:
    """Whether it is on, its key and its other settings."""
    with pool.connection() as conn:
        existing = conn.execute(
            "SELECT enabled, api_key, config FROM core_integrations WHERE provider = 'print_mail'"
        ).fetchone()
    enabled = bool(existing["enabled"]) if existing else False
    key = decrypt_secret((existing["api_key"] or "") if existing else "")
    cfg = decrypt_config_secrets(existing["config"] if (existing and isinstance(existing["config"], dict)) else {}, ("webhook_secret",))
    return enabled, key, cfg


def _save_print_mail(enabled: bool, key: str, cfg: dict, username: str) -> dict:
    with pool.connection() as conn:
        conn.execute(
            """
            INSERT INTO core_integrations
                (provider, enabled, api_key, config, last_status, updated_by, updated_at)
            VALUES ('print_mail', %s, %s, %s, 'Saved', %s, now())
            ON CONFLICT (provider) DO UPDATE SET
                enabled = EXCLUDED.enabled,
                api_key = EXCLUDED.api_key,
                config = EXCLUDED.config,
                last_status = 'Saved',
                updated_by = EXCLUDED.updated_by,
                updated_at = now()
            """,
            (enabled, encrypt_secret(key), Jsonb(encrypt_config_secrets(cfg, ("webhook_secret",))), username),
        )
        record_audit(
            username, "integrations.print_mail_updated", "core_integrations", "print_mail",
            f"Updated Print & Mail integration (vendor={cfg.get('vendor') or 'lob'}, enabled={enabled})", conn=conn,
        )
        return _load_print_mail_state(conn)


@router.put("/print-mail", response_model=PrintMailConfigOut, response_model_exclude_unset=True)
def update_print_mail_config(
    body: PrintMailConfigIn,
    admin: dict = Depends(require_infra_admin),
    _reauth: dict = Depends(require_recent_reauth),
):
    require_not_demo_mode("Modifying Print & Mail configuration")
    cur_enabled, cur_key, cur_cfg = _saved_print_mail()
    cur_destination, cur_webhook_secret = _print_mail_destination(cur_cfg), cur_cfg.get("webhook_secret") or ""

    new_key = cur_key if (body.api_key is None or not body.api_key.strip()) else body.api_key.strip()
    new_enabled = cur_enabled if body.enabled is None else bool(body.enabled)

    if body.vendor is not None:
        v = body.vendor.strip().lower()
        cur_cfg["vendor"] = v if v in ("lob", "postgrid", "custom_webhook") else "lob"
    active_vendor = (cur_cfg.get("vendor") or "lob").strip().lower()
    _apply_api_url(cur_cfg, body.api_url, active_vendor)
    require_new_secret(
        cur_key, bool((body.api_key or "").strip()), cur_destination, _print_mail_destination(cur_cfg),
        "You changed the print vendor or the API address. Enter the API key again so the saved one is not sent to a different company.",
    )
    _apply_letter_settings(cur_cfg, body)
    if active_vendor == "custom_webhook" and new_enabled:
        _require_own_webhook_url(cur_cfg)
    if new_enabled:
        _require_ready_to_mail(new_key, cur_cfg)

    ask_to_replace_secrets(
        (_KEY, cur_key, new_key),
        (_WEBHOOK_SECRET, cur_webhook_secret, cur_cfg.get("webhook_secret") or ""),
    )
    # audit-exempt: _save_print_mail calls record_audit()
    return _save_print_mail(new_enabled, new_key, cur_cfg, admin["username"])


@router.delete("/print-mail", response_model=PrintMailConfigOut, response_model_exclude_unset=True)
def delete_print_mail_config(
    admin: dict = Depends(require_infra_admin),
    _reauth: dict = Depends(require_recent_reauth),
):
    require_not_demo_mode("Removing Print & Mail configuration")
    _, key, cfg = _saved_print_mail()
    ask_to_replace_secrets(
        (_KEY, key, ""), (_WEBHOOK_SECRET, cfg.get("webhook_secret") or "", ""),
        also="Utility statements stop being mailed automatically, and the return address is deleted too.",
    )
    with pool.connection() as conn:
        conn.execute("DELETE FROM core_integrations WHERE provider = 'print_mail'")
        state = _load_print_mail_state(conn)
        record_audit(
            admin["username"],
            "integrations.print_mail_deleted",
            "core_integrations",
            "print_mail",
            "Deleted Print & Mail integration",
            conn=conn,
        )
    return state
