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

"""Application-level authenticated encryption at rest (MultiFernet) for DB secrets."""
import base64
import hashlib
import logging

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from .env import settings as env_settings
from .db import _read_secret

logger = logging.getLogger(__name__)

_ENC_PREFIX = "enc:v1:"
_DEV_FALLBACK_WARNED = False


def _normalize_fernet_key(raw_key: str) -> bytes:
    cleaned = raw_key.strip()
    try:
        Fernet(cleaned.encode("ascii"))
        return cleaned.encode("ascii")
    except ValueError:
        digest = hashlib.sha256(cleaned.encode("utf-8")).digest()
        return base64.urlsafe_b64encode(digest)


def _get_multi_fernet() -> MultiFernet:
    raw = _read_secret("SECRETS_ENCRYPTION_KEY_FILE", "SECRETS_ENCRYPTION_KEY")
    if raw:
        keys = [Fernet(_normalize_fernet_key(part)) for part in raw.split(",") if part.strip()]
        if keys:
            return MultiFernet(keys)

    session_secret = _read_secret("SESSION_SECRET_FILE", "SESSION_SECRET")
    if session_secret:
        derived = hashlib.sha256(b"dockethall-secrets-v1:" + session_secret.encode("utf-8")).digest()
        return MultiFernet([Fernet(base64.urlsafe_b64encode(derived))])

    is_prod = (
        env_settings.environment.strip().lower() in ("production", "prod")
        or env_settings.managed_hosting
    )
    allow_dev_key = (
        env_settings.allow_dev_encryption_key
        or env_settings.demo_mode
        or env_settings.civicdesk_test_pg.strip() == "1"
        # A plain-HTTP or unset address means a development machine.
        or not env_settings.app_base_url.strip().lower().startswith("https://")
    )
    if is_prod or not allow_dev_key:
        raise RuntimeError("SECRETS_ENCRYPTION_KEY or SECRETS_ENCRYPTION_KEY_FILE must be configured in production")

    global _DEV_FALLBACK_WARNED
    if not _DEV_FALLBACK_WARNED:
        _DEV_FALLBACK_WARNED = True
        logger.warning(
            "SECRETS_ENCRYPTION_KEY and SESSION_SECRET are both unset; using the static "
            "development fallback key. Do NOT use this in production—set "
            "SECRETS_ENCRYPTION_KEY (or ENVIRONMENT=production to enforce it)."
        )
    fallback = hashlib.sha256(b"dockethall-dev-secrets-v1").digest()
    return MultiFernet([Fernet(base64.urlsafe_b64encode(fallback))])


def encrypt_secret(plaintext: str | None) -> str:
    """Encrypt a non-empty secret string for DB storage using MultiFernet."""
    val = plaintext or ""
    if not val:
        return ""
    if val.startswith(_ENC_PREFIX):
        return val
    token = _get_multi_fernet().encrypt(val.encode("utf-8")).decode("ascii")
    return f"{_ENC_PREFIX}{token}"


def decrypt_secret(ciphertext: str | None) -> str:
    """Decrypt a stored secret string; passes through legacy unencrypted values.
    Returns ``""`` with a warning if the active encryption key cannot decrypt the ciphertext,
    allowing admins to overwrite stale/corrupted secrets instead of crashing configuration UIs.
    """
    val = ciphertext or ""
    if not val or not val.startswith(_ENC_PREFIX):
        return val
    token = val[len(_ENC_PREFIX):].encode("ascii")
    try:
        return _get_multi_fernet().decrypt(token).decode("utf-8")
    except InvalidToken:
        logger.warning("Failed to decrypt stored secret (key mismatch or rotation); returning empty string")
        return ""


def encrypt_config_secrets(cfg: dict | None, secret_keys: tuple[str, ...]) -> dict:
    """Return a shallow copy of cfg with specified string keys encrypted."""
    out = dict(cfg or {})
    for key in secret_keys:
        if key in out and isinstance(out[key], str) and out[key]:
            out[key] = encrypt_secret(out[key])
    return out


def decrypt_config_secrets(cfg: dict | None, secret_keys: tuple[str, ...]) -> dict:
    """Return a shallow copy of cfg with specified string keys decrypted."""
    out = dict(cfg or {})
    for key in secret_keys:
        if key in out and isinstance(out[key], str) and out[key]:
            out[key] = decrypt_secret(out[key])
    return out
