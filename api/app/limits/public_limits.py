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

"""Per-visitor request limits for public actions that need a tighter rule than the path-based ones."""
import hashlib
import hmac
import secrets

from fastapi import HTTPException

from ..db import read_secret
from .rate_limit import client_rate_key, get_client_ip, is_rate_limiting_enabled, rate_limiter
from ..db.rows import Conn
from .. import tenancy

_FALLBACK_CLIENT_KEY_SECRET = secrets.token_hex(32)


def within_limit(rule: str, who: str, limit: int, window_sec: int, held: Conn | None = None) -> bool:
    """Count one use of ``rule`` by ``who`` in the current city and say whether it is within the limit.

    Give an internet address as it is, with nothing added, so that one IPv6 network counts as one visitor.
    Inside a transaction pass its connection as ``held``: a use that is undone is then not counted either.
    """
    if not is_rate_limiting_enabled():
        return True

    tenant = tenancy.get_current_tenant_slug()
    allowed, _, _ = rate_limiter.check(f"{tenant}:{rule}", who, limit, window_sec, held)
    return allowed


def enforce_visitor_limit(request, rule: str, limit: int, window_sec: int, held: Conn | None = None) -> None:
    if not within_limit(rule, get_client_ip(request), limit, window_sec, held):
        raise HTTPException(status_code=429, detail="Too many requests. Please wait a while and try again.")


# How much more a visitor may send in a day to a form or a post that already holds as much as it takes.
_MORE_WHEN_FULL = 5
# How many emails to staff the filings of one kind may cause in an hour, from one visitor and from everybody together.
_STAFF_MAILS_PER_VISITOR = 5
_STAFF_MAILS_PER_KIND = 20


def may_add_when_full(conn: Conn, request, rule: str) -> bool:
    """Whether a visitor may still add to a form or post that is full, so that a flood from others does not close it."""
    return is_rate_limiting_enabled() and within_limit(f"{rule}:full", get_client_ip(request), _MORE_WHEN_FULL, 86400, conn)


def may_email_staff(conn: Conn, request, kind: str) -> bool:
    """Whether staff are emailed about one more filing from the public. It is saved, and waits in their list, either way.

    Staff get one email for each filing. They are not grouped, and there is no wait between two. A visitor's own share is counted first, so that one sender cannot use up everybody's.
    """
    if request is not None and not within_limit(f"staff_mail:{kind}", get_client_ip(request), _STAFF_MAILS_PER_VISITOR, 3600, conn):
        return False
    return within_limit(f"staff_mail:{kind}", "everybody", _STAFF_MAILS_PER_KIND, 3600, conn)


def client_key(address: str, purpose: str) -> str:
    """One-way code for a visitor's network address, to count what one connection sends without storing the address."""
    secret = (
        read_secret("SESSION_SECRET_FILE", "SESSION_SECRET")
        or read_secret("SECRETS_ENCRYPTION_KEY_FILE", "SECRETS_ENCRYPTION_KEY")
        or _FALLBACK_CLIENT_KEY_SECRET
    )
    message = f"{purpose}:{tenancy.get_current_tenant_slug()}:{client_rate_key(address)}"
    return hmac.new(secret.encode("utf-8"), message.encode("utf-8"), hashlib.sha256).hexdigest()[:32]


def visitor_key(request) -> str:
    """The code to count a visitor's unfinished requests under, or "" when limits are off and nobody is counted.

    Neighbours, an office or a mobile network may share one, so a limit on it must leave room for them.
    """
    return client_key(get_client_ip(request), "visitor") if is_rate_limiting_enabled() else ""
