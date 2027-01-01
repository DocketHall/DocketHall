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

"""The emails about a request for an accessible version of a document."""
import re
from typing import Any

from .. import registry
from ..messages import mail
from ..db.rows import Conn
from .exemptions import is_public_document
from .status import contact_line

# A page of this site: one leading slash, and nothing that could make it read as more text or another address.
_OWN_PATH_RE = re.compile(r"/(?!/)[A-Za-z0-9_./#-]*")


def is_reachable(contact: dict[str, Any]) -> bool:
    """Whether the city gave a phone number or email address for accessibility questions."""
    return bool(contact["contact_phone"] or contact["contact_email"])


def _questions(contact: dict[str, Any]) -> str:
    return f"Questions: {contact_line(contact)}" if is_reachable(contact) else ""


def send_receipt(conn: Conn, email: str, contact: dict[str, Any], request_id: int, answer_by: str) -> bool:
    """Tell the person who asked that the request arrived. Nothing they typed is repeated."""
    lines = [
        f"We received your request for an accessible version of a document. Request number: {request_id}.",
        f"We aim to answer by {answer_by}.",
        _questions(contact),
    ]
    subject = f"We received your accessibility request #{request_id}"
    return mail.send_direct_email([email], subject, "\n\n".join(filter(None, lines)), conn=conn) > 0


def _document_lines(conn: Conn, source_type: str, source_id: int | None, document_url: str) -> str:
    """Which document was asked about, from the city's own records; failing that, the page of this site it named."""
    found = registry.find_stored_pdf_kind(source_type)
    base = mail.email_base_url()
    if found and source_id and is_public_document(conn, source_type, source_id):
        kind = found[1]
        saved = kind.stored_in.find(conn, source_id)
        if saved:
            link = f"\n{base}{kind.public_url(conn, source_id)}" if base else ""
            return f"Document: {saved['label']}{link}"
    if base and _OWN_PATH_RE.fullmatch(document_url):
        return f"Asked from this page of your site: {base}{document_url}"
    return "The request itself names the document."


def tell_staff(
    conn: Conn, contact: dict[str, Any], request_id: int, answer_by: str, *,
    source_type: str, source_id: int | None, document_url: str,
) -> None:
    """Tell the city's accessibility contact about a new request.

    The request is from anyone on the internet, so none of what they typed goes into the email.
    """
    mail.send_direct_email(
        [contact["contact_email"]],
        f"New request for an accessible version #{request_id}",
        f"Someone asked for an accessible version of a document. Request number: {request_id}.\n\n"
        f"Answer by {answer_by}.\n\n{_document_lines(conn, source_type, source_id, document_url)}",
        link_path="/app/pdf-accessibility/requests",
        conn=conn,
    )


def send_result(conn: Conn, contact: dict[str, Any], request: dict[str, Any], web_version: str) -> bool:
    """Tell the person who asked how it ended, with a link to the web version when there is one.

    Anyone may have asked in this person's name, so the document title that was typed is not repeated.
    """
    ready = request["status"] == "fulfilled"
    outcome = "is ready" if ready else "could not be completed as requested"
    base = mail.email_base_url() if ready and web_version else ""
    lines = [
        f"Your request #{request['id']} for an accessible version of a document {outcome}.",
        f"Read the accessible version: {base}{web_version}" if base else "",
        request["resolution_note"],
        _questions(contact),
    ]
    subject = f"Your accessibility request #{request['id']}"
    return mail.send_direct_email([request["requester_email"]], subject, "\n\n".join(filter(None, lines)), conn=conn) > 0
