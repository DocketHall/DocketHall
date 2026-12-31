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
"""Which saved passwords and keys the server's key no longer opens, as after a move to a server with another key.

Until they are entered again the site works as if they were not set: no email, no card payments, and nobody with
two-factor sign-in can sign in. So somebody has to be told.
"""

import logging

from ..auth import user_queries
from ..credentials.crypto import cannot_be_read, is_encrypted
from ..db.rows import Conn
from ..integrations import queries as integration_queries
from ..messages import webhook_queries

logger = logging.getLogger(__name__)

_CALLED = {
    "gmail_smtp": "the email server", "stripe": "Stripe", "google_cloud": "Google Cloud", "o365_sso": "Microsoft sign-in",
    "gemini_ai": "the AI assistant (Gemini)", "meta_ai": "the AI assistant (Meta)", "offsite_backup_policy": "the offsite backup",
    "print_mail": "print and mail",
}


def unreadable_secrets(conn: Conn) -> list[str]:
    """What each one belongs to, in words."""
    found = [
        _CALLED.get(row["provider"], row["provider"].replace("_", " "))
        for row in integration_queries.every_provider(conn)
        if any(cannot_be_read(value) for value in (row["api_key"], *(row["config"] or {}).values()) if is_encrypted(value))
    ]
    found += [f"the webhook {row['name']}" for row in webhook_queries.saved_secrets(conn) if cannot_be_read(row["secret"])]
    found += [f"two-factor sign-in of {row['username']}" for row in user_queries.saved_second_factors(conn) if cannot_be_read(row["totp_secret"])]
    return found


def log_unreadable_secrets(conn: Conn, city: str) -> None:
    if found := unreadable_secrets(conn):
        logger.error(
            "City %s: the server's key does not open what is saved for: %s. Set SECRETS_ENCRYPTION_KEY to the key it was "
            "saved with, or enter them again", city, ", ".join(found),
        )
