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

"""The email that a person gets when a public form of theirs has arrived."""

from . import mail
from .rate_limit import check_public_confirm_email_rate_limit
from .rows import Conn


def send_receipt(conn: Conn, email: str, subject: str, body: str, link_path: str = "", *, purpose: str) -> bool:
    """Send the number of what was just sent in to the address given with it.

    Anyone can type someone else's address, so ``body`` repeats nothing that was typed, and each address gets a limited
    number for each ``purpose``. True when that limit held the message back, so that the screen can say so.
    """
    if "@" not in email:
        return False
    if not check_public_confirm_email_rate_limit(email, purpose):
        return True
    mail.send_direct_email([email], f"[DocketHall] {subject}", body, link_path=link_path, conn=conn)
    return False
