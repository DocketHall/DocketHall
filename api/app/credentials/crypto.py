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
from typing import TypeGuard

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from ..env import settings as env_settings
from ..db import read_secret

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
    raw = _own_key()
    if raw:
        keys = [Fernet(_normalize_fernet_key(part)) for part in raw.split(",") if part.strip()]
        if keys:
            return MultiFernet(keys)

    session_secret = read_secret("SESSION_SECRET_FILE", "SESSION_SECRET")
    if session_secret:
        derived = hashlib.sha256(b"dockethall-secrets-v1:" + session_secret.encode("utf-8")).digest()
        return MultiFernet([Fernet(base64.urlsafe_b64encode(derived))])

    is_prod = (
        env_settings.environment.strip().lower() in ("production", "prod")
        or env_settings.managed_hosting
    )
    allow_dev_key = env_settings.allow_dev_encryption_key or env_settings.dockethall_test_pg.strip() == "1"
    if is_prod or not allow_dev_key:
        raise RuntimeError(
            "No encryption key is set. Set SECRETS_ENCRYPTION_KEY (or SECRETS_ENCRYPTION_KEY_FILE) to a long random value "
            "and keep a copy: the passwords and keys saved in DocketHall cannot be read without it. "
            "A development or demonstration server can use the built-in key, which is public, with "
            "ALLOW_DEV_ENCRYPTION_KEY=true, unless ENVIRONMENT=production or MANAGED_HOSTING=true."
        )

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


def check_key() -> None:
    """Stop the start, with what to do about it, rather than fail at the first password somebody saves."""
    _get_multi_fernet()
    if depends_on_session_secret():
        logger.warning(
            "SECRETS_ENCRYPTION_KEY is not set, so saved passwords and keys are encrypted with a key made from "
            "SESSION_SECRET. Changing SESSION_SECRET would make all of them unreadable. Set SECRETS_ENCRYPTION_KEY to a "
            "long random value, then enter the passwords and keys again."
        )


def _own_key() -> str:
    return read_secret("SECRETS_ENCRYPTION_KEY_FILE", "SECRETS_ENCRYPTION_KEY")


def depends_on_session_secret() -> bool:
    return not any(key.strip() for key in _own_key().split(",")) and bool(read_secret("SESSION_SECRET_FILE", "SESSION_SECRET"))


def is_encrypted(value: object) -> TypeGuard[str]:
    return isinstance(value, str) and value.startswith(_ENC_PREFIX)


def cannot_be_read(ciphertext: str | None) -> bool:
    """Whether a secret is stored but the current key does not open it."""
    return bool(ciphertext) and not decrypt_secret(ciphertext)


def encrypt_secret(plaintext: str | None) -> str:
    """Encrypt a non-empty secret string for DB storage using MultiFernet.

    Text that looks encrypted is encrypted like any other. Kept as given, somebody who had seen another city's
    encrypted password could save it as their own, and the server would decrypt and use it for them.
    """
    val = plaintext or ""
    if not val:
        return ""
    token = _get_multi_fernet().encrypt(val.encode("utf-8")).decode("ascii")
    return f"{_ENC_PREFIX}{token}"


def decrypt_secret(ciphertext: str | None) -> str:
    """Decrypt a stored secret string.
    Returns ``""`` with a warning if it is not encrypted or the active key cannot decrypt it,
    allowing admins to overwrite stale/corrupted secrets instead of crashing configuration UIs.
    """
    val = ciphertext or ""
    if not val:
        return ""
    if not val.startswith(_ENC_PREFIX):
        logger.warning("A stored secret is not encrypted, so it is not used; enter it again")
        return ""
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
