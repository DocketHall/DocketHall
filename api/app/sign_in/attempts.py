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

"""Checks of a password or a code, and the count of failed tries that locks an account for a while."""
from fastapi import HTTPException, Request

from ..limits import rate_limit
from ..auth.config import SESSION_COOKIE, session_token_hash
from ..auth.passwords import verify_password
from ..auth.platform_support import has_second_factor, raise_platform_totp, verify_platform_totp
from ..auth.two_factor import verify_totp_step
from ..credentials.crypto import decrypt_secret
from ..db import pool
from ..db.rows import Row


def refuse_for_now(seconds: int, what: str = "login") -> HTTPException:
    return HTTPException(
        status_code=429,
        detail=f"Too many failed {what} attempts. Try again in {seconds} seconds.",
        headers={"Retry-After": str(seconds)},
    )


# Failed sign-ins are counted also when RATE_LIMIT_ENABLED is off: that setting is for how often anybody may ask.


def refuse_if_locked(account: str, client_ip: str, what: str = "login", *, known_device: bool = False) -> None:
    locked_for = rate_limit.login_tracker.is_locked(account, client_ip, known_device=known_device)
    if locked_for > 0:
        raise refuse_for_now(locked_for, what)


def count_failure(account: str, client_ip: str) -> None:
    rate_limit.login_tracker.record_failure(account, client_ip)


def forget_failures(account: str, client_ip: str) -> None:
    rate_limit.login_tracker.clear(account, client_ip)


# Someone who is signed in confirms the password under these. Strangers' failed sign-ins do not hold them up, or
# anybody who knows a name could keep its owner from changing the password. So that a stolen session cannot guess
# from many addresses instead, its own wrong guesses are also counted together.


def _session_key(request: Request) -> str:
    return f"session:{session_token_hash(request.cookies.get(SESSION_COOKIE) or '')}"


def refuse_confirming_if_locked(user: dict, request: Request) -> None:
    refuse_if_locked(user["username"], rate_limit.get_client_ip(request), "password", known_device=True)
    refuse_if_locked(_session_key(request), "any", "password")


def count_wrong_confirmation(user: dict, request: Request) -> None:
    count_failure(user["username"], rate_limit.get_client_ip(request))
    count_failure(_session_key(request), "any")


def forget_wrong_confirmations(user: dict, request: Request) -> None:
    forget_failures(user["username"], rate_limit.get_client_ip(request))
    forget_failures(_session_key(request), "any")


class WrongCode(HTTPException):
    """A missing or wrong authenticator code. Caught outside the transaction, to be counted as a failed attempt."""


def used_code(row: Row, code: str, *, wrong: int = 401) -> int | None:
    """The time step of an accepted code, or None when the account has no second factor. `row` must be locked."""
    if not (row["totp_enabled"] and row["totp_secret"]):
        return None
    if not (code or "").strip():
        raise WrongCode(status_code=wrong, detail="TOTP verification code required", headers={"X-TOTP-Required": "true"})
    step = verify_totp_step(decrypt_secret(row["totp_secret"]), code, min_step=int(row["totp_last_step"] or 0))
    if step is None:
        raise WrongCode(status_code=wrong, detail="Invalid TOTP verification code")
    return step


def confirm_password(
    user: dict, password: str, request: Request, *, wrong: int = 401, detail: str = "Invalid password"
) -> str:
    """Refuse a wrong password, or return the hash it matches.

    Checking takes a while on purpose, so no database connection is held meanwhile. The caller then locks the
    account by id and this hash, which finds nothing if it was disabled or got another password since.
    """
    with pool.connection() as conn:
        row = conn.execute("SELECT password_hash FROM users WHERE id = %s AND is_active", (user["id"],)).fetchone()
    if not (row and verify_password(password, row["password_hash"])):
        count_wrong_confirmation(user, request)
        raise HTTPException(status_code=wrong, detail=detail)
    return row["password_hash"]


# Codes that may be tried with the right support password, on all cities together.
_SUPPORT_CODES, _SUPPORT_CODES_SECONDS = 20, 300


def check_support_code(code: str) -> None:
    if (code or "").strip() and has_second_factor():
        allowed, _, retry_after = rate_limit.rate_limiter.check(
            "platform_support_code", "all", _SUPPORT_CODES, _SUPPORT_CODES_SECONDS
        )
        if not allowed:
            raise refuse_for_now(retry_after)
    problem = verify_platform_totp(code)
    if problem:
        raise_platform_totp(problem)
