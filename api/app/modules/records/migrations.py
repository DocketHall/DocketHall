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

"""Changes to the tables of public records since they were first made."""
from ...migrations import Migration
from ...db.rows import Conn
from ...schema_changes.text_to_cents import OldAmount, TextToCents, amount_or_free
from ...schema_changes.text_to_dates import TextToDates, unreadable


def _keep_hidden(conn: Conn) -> None:
    """A record that was to come off the site on a day nobody can read was not public. Without a day it would be."""
    ids = [row["id"] for row in unreadable(conn, "repository_documents", "expiration_date")]
    conn.execute(
        "UPDATE repository_documents SET is_public = FALSE WHERE id = ANY(%s) AND auto_unpublish_on_expire", (ids,)
    )


MIGRATIONS: tuple[Migration, ...] = (
    TextToDates(
        version="0001",
        name="record_dates",
        columns=(
            ("repository_documents", "effective_date"),
            ("repository_documents", "expiration_date"),
            ("public_records_requests", "due_date"),
        ),
        first=_keep_hidden,
    ),
    TextToCents(version="0002", name="records_fees_in_cents", amounts=(
        OldAmount(
            "public_records_requests", "fee_estimate", (("fee_estimate_cents", "BIGINT CHECK (fee_estimate_cents >= 0)"),),
            amount_or_free("fee_estimate_cents"),
        ),
    )),
)
