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

"""Password strength and hashing."""
import base64
import hashlib
import hmac
import secrets
from fastapi import HTTPException

PBKDF2_ITERATIONS = 600_000


_PRIVILEGED_ROLES = {"admin", "admin_staff", "non_admin_staff", "council_member"}


_COMMON_BREACHED_PASSWORDS = {
    "password",
    "password123",
    "12345678",
    "123456789",
    "123456789012",
    "admin123",
    "admin1234",
    "qwerty123",
    "welcome123",
    "changeme",
    "changeme123",
    "dockethall",
    "letmein123",
}


def min_password_length(role: str | None) -> int:
    return 12 if role in _PRIVILEGED_ROLES else 8


def validate_password_strength(password: str, username: str = "", *, role: str = "applicant") -> None:
    """The one rule for a password somebody chooses. It is kept as typed: a space in it is part of it."""
    min_len = min_password_length(role)
    if len(password) < min_len:
        raise HTTPException(status_code=400, detail=f"Password must be at least {min_len} characters")
    if len(set(password.strip())) <= 1:
        raise HTTPException(status_code=400, detail="Password cannot be only spaces or one character repeated")
    if username and password.strip().lower() == username.strip().lower():
        raise HTTPException(status_code=400, detail="Password must not match username")
    if password.strip().lower() in _COMMON_BREACHED_PASSWORDS:
        raise HTTPException(status_code=400, detail="Password is too common; choose a stronger password")


def hash_password(password: str) -> str:
    if len(password) > 1024:
        raise HTTPException(status_code=400, detail="Password exceeds maximum length of 1024 characters")
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ITERATIONS)
    def b64(b):
        return base64.b64encode(b).decode()
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${b64(salt)}${b64(dk)}"


def verify_password(password: str, stored: str) -> bool:
    if not password or len(password) > 1024:
        return False
    try:
        algo, iters, salt_b64, hash_b64 = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac(
            "sha256", password.encode(), base64.b64decode(salt_b64), int(iters)
        )
        return hmac.compare_digest(dk, base64.b64decode(hash_b64))
    except (AttributeError, TypeError, ValueError, OverflowError):
        return False


_DUMMY_HASH = hash_password(secrets.token_hex(8))  # equalises timing for unknown users
