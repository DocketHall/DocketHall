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

"""The city's Google Cloud API key."""
import json
import logging
import urllib.request

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..other_sites import http_client
from ..audit import record_audit
from ..auth import config as auth_config
from ..auth.config import require_not_demo_mode
from ..auth.sessions import require_admin, require_infra_admin, require_recent_reauth
from ..credentials.crypto import decrypt_secret, encrypt_secret
from ..db import pool
from ..env import is_managed_hosting
from ..db.rows import Conn
from ..credentials.key_masks import mask_key
from .queries import saved_key
from ..credentials.saved_secrets import ask_to_replace_secrets
from .answers import GoogleConfigOut, GoogleKeyCheckedOut


router = APIRouter()
logger = logging.getLogger(__name__)
GOOGLE_DISCOVERY_URL = "https://www.googleapis.com/discovery/v1/apis?fields=kind"


def _read_google_error(exc: urllib.error.HTTPError) -> tuple[str, str]:
    """The message and the reason code in Google's error answer."""
    body_bytes = exc.read(64 * 1024)
    msg = f"HTTP {exc.code}"
    reason = ""
    try:
        payload = json.loads(body_bytes.decode("utf-8"))
        err = payload.get("error") or {}
        if err.get("message"):
            msg = err["message"]
        for d in err.get("details") or []:
            if isinstance(d, dict) and d.get("reason"):
                reason = d["reason"]
                break
    except (ValueError, AttributeError, TypeError):
        pass
    return msg, reason


def _judge_google_error(exc: urllib.error.HTTPError) -> tuple[bool, str]:
    """A key that may not use this API is still a real key."""
    msg, reason = _read_google_error(exc)
    if reason in ("API_KEY_SERVICE_BLOCKED", "SERVICE_DISABLED") or (
        exc.code == 403 and "permission denied on the service" in msg.lower()
    ):
        return True, "Valid Google Cloud API key (authenticated; restricted to selected Google Cloud APIs)."
    return False, f"Google Cloud rejected the API key: {msg}"


def _validate_google_api_key(api_key: str) -> tuple[bool, str]:
    """Validate a Google Cloud API key by calling Google's Discovery API."""
    if auth_config.is_demo_mode():
        return False, "External API key validation is disabled in the public demo."
    key = (api_key or "").strip()
    if not key:
        return False, "API key cannot be empty."

    req = urllib.request.Request(
        GOOGLE_DISCOVERY_URL,
        headers={"X-Goog-Api-Key": key, "Accept": "application/json"},
        method="GET",
    )
    try:
        with http_client.vendor_urlopen(http_client.GOOGLE, req) as resp:
            if resp.status == 200:
                return True, "Valid Google Cloud API key (Discovery API responded 200 OK)."
            return False, f"Unexpected response from Google Cloud API (HTTP {resp.status})."
    except urllib.error.HTTPError as exc:
        return _judge_google_error(exc)
    except Exception:
        logger.warning("Unable to reach Google Cloud API for validation", exc_info=True)
        return False, "Unable to reach Google Cloud API for validation."


def _load_google_cloud_state(conn: Conn) -> dict:
    row = conn.execute(
        "SELECT enabled, api_key, project_id, validated_at, last_status, updated_by, updated_at "
        "FROM core_integrations WHERE provider = 'google_cloud'"
    ).fetchone()
    if not row:
        return {
            "provider": "google_cloud",
            "enabled": False,
            "has_api_key": False,
            "api_key_masked": "",
            "project_id": "",
            "validated_at": None,
            "last_status": "",
            "updated_by": "",
            "updated_at": None,
        }
    plain_key = decrypt_secret(row["api_key"] or "")
    return {
        "provider": "google_cloud",
        "enabled": bool(row["enabled"]),
        "has_api_key": bool(plain_key.strip()),
        "api_key_masked": mask_key(plain_key),
        "project_id": row["project_id"] or "",
        "validated_at": row["validated_at"].isoformat() if row["validated_at"] else None,
        "last_status": row["last_status"] or "",
        "updated_by": row["updated_by"] or "",
        "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
    }


class GoogleCloudConfigIn(BaseModel):
    api_key: str | None = Field(None, max_length=512)
    project_id: str | None = Field(None, max_length=128)
    enabled: bool | None = None
    validate_key: bool = True


class GoogleCloudValidateIn(BaseModel):
    api_key: str | None = Field(None, max_length=512)


@router.get("/google-cloud", response_model=GoogleConfigOut, response_model_exclude_unset=True)
def get_google_cloud_config(user: dict = Depends(require_admin)):
    with pool.connection() as conn:
        state = _load_google_cloud_state(conn)
    if is_managed_hosting() and not user.get("is_platform_support"):
        return {
            "provider": "google_cloud",
            "managed": True,
            "enabled": state["enabled"],
            "has_api_key": state["has_api_key"],
        }
    return state


@router.put("/google-cloud", response_model=GoogleConfigOut, response_model_exclude_unset=True)
def update_google_cloud_config(
    body: GoogleCloudConfigIn,
    admin: dict = Depends(require_infra_admin),
    _reauth: dict = Depends(require_recent_reauth),
):
    require_not_demo_mode("Modifying Google Cloud configuration")
    with pool.connection() as conn:
        existing = conn.execute(
            "SELECT enabled, api_key, project_id, validated_at, last_status "
            "FROM core_integrations WHERE provider = 'google_cloud'"
        ).fetchone()

    cur_enabled = bool(existing["enabled"]) if existing else False
    cur_key = decrypt_secret((existing["api_key"] or "") if existing else "")
    cur_project = (existing["project_id"] or "") if existing else ""
    cur_val_at = existing["validated_at"] if existing else None
    cur_status = (existing["last_status"] or "") if existing else ""

    new_key = cur_key if body.api_key is None else body.api_key.strip()
    new_project = cur_project if body.project_id is None else body.project_id.strip()
    new_enabled = cur_enabled if body.enabled is None else bool(body.enabled)

    if new_enabled and not new_key:
        raise HTTPException(status_code=400, detail="An API key is required to enable Google Cloud integration")

    validated_sql = "%s"
    validated_param = cur_val_at
    new_status = cur_status

    if body.api_key is not None:
        if new_key == "":
            new_enabled = False
            validated_param = None
            new_status = ""
        elif body.validate_key:
            ok, msg = _validate_google_api_key(new_key)
            if not ok:
                raise HTTPException(status_code=400, detail=msg)
            validated_sql = "now()"
            validated_param = None
            new_status = msg
        else:
            validated_param = None
            new_status = "Saved without validation"

    ask_to_replace_secrets(("Google Cloud API key", cur_key, new_key))
    with pool.connection() as conn:
        if validated_sql == "now()":
            conn.execute(
                """
                INSERT INTO core_integrations
                    (provider, enabled, api_key, project_id, validated_at, last_status, updated_by, updated_at)
                VALUES ('google_cloud', %s, %s, %s, now(), %s, %s, now())
                ON CONFLICT (provider) DO UPDATE SET
                    enabled = EXCLUDED.enabled,
                    api_key = EXCLUDED.api_key,
                    project_id = EXCLUDED.project_id,
                    validated_at = now(),
                    last_status = EXCLUDED.last_status,
                    updated_by = EXCLUDED.updated_by,
                    updated_at = now()
                """,
                (new_enabled, encrypt_secret(new_key), new_project, new_status, admin["username"]),
            )
        else:
            conn.execute(
                """
                INSERT INTO core_integrations
                    (provider, enabled, api_key, project_id, validated_at, last_status, updated_by, updated_at)
                VALUES ('google_cloud', %s, %s, %s, %s, %s, %s, now())
                ON CONFLICT (provider) DO UPDATE SET
                    enabled = EXCLUDED.enabled,
                    api_key = EXCLUDED.api_key,
                    project_id = EXCLUDED.project_id,
                    validated_at = EXCLUDED.validated_at,
                    last_status = EXCLUDED.last_status,
                    updated_by = EXCLUDED.updated_by,
                    updated_at = now()
                """,
                (new_enabled, encrypt_secret(new_key), new_project, validated_param, new_status, admin["username"]),
            )
        state = _load_google_cloud_state(conn)
        record_audit(
            admin["username"],
            "integrations.google_cloud_updated",
            "core_integrations",
            "google_cloud",
            f"Updated Google Cloud integration (enabled={new_enabled})",
            conn=conn,
        )
    return state


@router.post("/google-cloud/validate", response_model=GoogleKeyCheckedOut, response_model_exclude_unset=True)
def validate_google_cloud_key(body: GoogleCloudValidateIn, admin: dict = Depends(require_infra_admin)):
    require_not_demo_mode("Validating Google Cloud API key")
    typed_key = (body.api_key or "").strip()
    testing_saved = not typed_key
    with pool.connection() as conn:
        if testing_saved:
            row = conn.execute(
                "SELECT api_key FROM core_integrations WHERE provider = 'google_cloud'"
            ).fetchone()
            key_to_test = decrypt_secret((row[0] or "").strip()) if row else ""
            if not key_to_test:
                raise HTTPException(status_code=400, detail="No Google Cloud API key is currently configured")
        else:
            key_to_test = typed_key

    ok, msg = _validate_google_api_key(key_to_test)
    with pool.connection() as conn:
        if testing_saved:
            conn.execute(
                "UPDATE core_integrations SET "
                "validated_at = CASE WHEN %s THEN now() ELSE validated_at END, "
                "last_status = %s, updated_by = %s, updated_at = now() "
                "WHERE provider = 'google_cloud'",
                (ok, msg, admin["username"]),
            )
        state = _load_google_cloud_state(conn)
        record_audit(
            admin["username"], "integrations.google_cloud_validated", "core_integrations", "google_cloud",
            f"Validated Google Cloud API key (valid={ok}, saved={testing_saved})", conn=conn,
        )
    return {"valid": ok, "message": msg, "config": state}


@router.delete("/google-cloud", response_model=GoogleConfigOut, response_model_exclude_unset=True)
def delete_google_cloud_config(
    admin: dict = Depends(require_infra_admin),
    _reauth: dict = Depends(require_recent_reauth),
):
    require_not_demo_mode("Removing Google Cloud configuration")
    with pool.connection() as conn:
        ask_to_replace_secrets(
            ("Google Cloud API key", saved_key(conn, "google_cloud"), ""),
            also="The Google Cloud project is removed too.",
        )
        conn.execute("DELETE FROM core_integrations WHERE provider = 'google_cloud'")
        state = _load_google_cloud_state(conn)
        record_audit(
            admin["username"],
            "integrations.google_cloud_deleted",
            "core_integrations",
            "google_cloud",
            "Deleted Google Cloud integration",
            conn=conn,
        )
    return state
