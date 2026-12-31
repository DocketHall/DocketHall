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
"""Emails the administrators of a server's first city: what the scripts on the host use when a backup or a health check fails.

Run it in the API's container, with the text on standard input::

    echo "What happened." | python -m app.setup.tell_admins "The nightly backup failed"
"""

import sys

from .. import tenancy
from ..auth import user_queries
from ..db import open_pool, pool
from ..messages import mail


_MOST_TEXT = 100_000


def tell(subject: str, text: str) -> int:
    """How many people are written to. Nobody, when the site sends no email."""
    with tenancy.tenant_context("default", "public"), pool.connection() as conn:
        return mail.send_direct_email(user_queries.admin_addresses(conn), subject, text, conn=conn)


def main() -> int:
    open_pool()
    told = tell(sys.argv[1], sys.stdin.read(_MOST_TEXT))
    print(f"{told} told by email")
    return 0 if told else 1


if __name__ == "__main__":
    sys.exit(main())
