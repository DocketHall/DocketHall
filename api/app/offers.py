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


"""What one module offers to the others.

A module may be off, or not in the app at all, so another never imports it. It asks ``registry.find_offer`` for the
kind of offer it wants, and does without when the answer is None. Each kind is a class here, with the functions it is
made of and the types they take. The module that offers it lists one in ``CivicModule.offers``.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, ClassVar, NamedTuple, Protocol

from .stand_ins import SYSTEM
from .rows import Conn, Row


class Offer:
    """One kind of offer. Make each a frozen dataclass."""

    # True: any number of modules may offer it, and ``registry.find_offers`` finds them all.
    from_several: ClassVar[bool] = False


class AdoptedText(NamedTuple):
    chapter_id: int
    section_number: str
    # Blank keeps the section's current title or text. A new section needs text, and may use `new_title`.
    title: str
    new_title: str
    body: str
    ordinance_number: str
    effective_date: date | None
    change_summary: str
    # For a section that exists; None leaves it as it is.
    is_published: bool | None
    publish_new: bool


class AdoptText(Protocol):
    def __call__(self, conn: Conn, text: AdoptedText, *, edited_by: str) -> tuple[int, str]: ...


@dataclass(frozen=True)
class CodeAdoption(Offer):
    """Putting adopted ordinance text into the City Code."""

    # Updates the section, or creates it. Returns its ID and what was done.
    adopt: AdoptText


class CitedSection(NamedTuple):
    """A section of the City Code, as shown beside what refers to it."""

    id: int
    section_number: str
    title: str
    summary: str
    chapter_number: str
    chapter_title: str


@dataclass(frozen=True)
class CodeCitations(Offer):
    """Referring to sections of the City Code."""

    # Those of the sections that exist, by ID, whether or not they are published.
    sections: Callable[[Conn, list[int]], dict[int, CitedSection]]
    # The number and title of each section the public may see, in the order of the code.
    published: Callable[[Conn], list[tuple[str, str]]]


class CodeCase(NamedTuple):
    id: int
    complaint_number: str
    subject_property_address: str
    ordinance_section: str
    status: str
    enforcement_stage: str
    nov_compliance_deadline: date | None
    reinspection_date: date | None
    citation_amount_cents: int | None
    conduct_description: str
    created_at: datetime


class CaseTotals(NamedTuple):
    total: int
    open: int
    # Open cases whose compliance deadline or reinspection is before today.
    overdue: int


@dataclass(frozen=True)
class CodeCases(Offer):
    """Code enforcement cases about a property. They may be private: check ``complaints.manage`` first."""

    # Those whose address matches a regular expression, whatever its capitals, newest first.
    at_address: Callable[[Conn, str], list[CodeCase]]
    # Takes today's date in the city.
    totals: Callable[[Conn, date], CaseTotals]
    # How many are open at each address, in small letters.
    open_by_address: Callable[[Conn], dict[str, int]]


class ArchivedFile(NamedTuple):
    """A file already copied into storage for the record."""

    title: str
    filename: str
    content_type: str
    size_bytes: int
    sha256: str
    object_key: str


class ArchivedRecord(NamedTuple):
    doc_number: str
    category: str
    title: str
    counterparty: str
    effective_date: date | None
    expiration_date: date | None
    notes: str
    is_public: bool
    files: list[ArchivedFile]


class ArchiveRecord(Protocol):
    def __call__(self, conn: Conn, record: ArchivedRecord, *, created_by: str) -> int: ...


class ArchiveWithNumber(Protocol):
    def __call__(self, conn: Conn, record: ArchivedRecord, *, created_by: str) -> tuple[int, str]: ...


@dataclass(frozen=True)
class RecordsArchive(Offer):
    """Keeping a document from elsewhere in the city's records."""

    # Returns the new record's ID.
    archive: ArchiveRecord
    # The same, but the record gets the next number of its own. Returns its ID and that number. Raises an
    # HTTPException when a text is too long.
    archive_with_number: ArchiveWithNumber


class BacklogItem(NamedTuple):
    title: str
    description: str
    section: str
    target_body: str
    target_date: str | None


@dataclass(frozen=True)
class AgendaBacklog(Offer):
    """Asking for something to be put on a meeting's agenda."""

    # Adds an item that is on no agenda yet, and returns its ID.
    add: Callable[[Conn, BacklogItem], int]


class MeetingItem(NamedTuple):
    title: str
    description: str
    section: str


class AddToMeeting(Protocol):
    def __call__(self, conn: Conn, agenda_id: int, item: MeetingItem, user: dict) -> int: ...


@dataclass(frozen=True)
class MeetingItems(Offer):
    """Putting something on the agenda of a meeting."""

    # Adds the item at the end and returns its ID. Raises an HTTPException when there is no such agenda, when this
    # person may not change it any more, and a ValidationError when a text is too long.
    add: AddToMeeting


@dataclass(frozen=True)
class BodySeats(Offer):
    """Who sits on a council or board."""

    # The names of the people on the body with exactly this name, or none when the city has not listed them.
    members: Callable[[Conn, str], list[str]]


@dataclass(frozen=True)
class MeetingDefaults(Offer):
    """The usual time and place of meetings, which new agendas start with."""

    # Saves `meeting_time` and `meeting_location`, or the one given, as the settings screen does, for this person.
    save: Callable[[dict[str, str], dict], None]


class BillFine(Protocol):
    def __call__(
        self, conn: Conn, *, complaint_number: str, property_address: str, ordinance_section: str, fine_cents: int,
        violator_name: str = "", due_date: date | None = None, actor_username: str = SYSTEM,
    ) -> list[str]: ...


@dataclass(frozen=True)
class FineBilling(Offer):
    """Billing a fine set on a code case."""

    # Adds the bill, corrects it when the fine has changed, or waives it when the fine is 0 and answers what that does.
    bill: BillFine


class PublicMeeting(NamedTuple):
    id: int
    title: str
    body: str
    meeting_date: date
    meeting_time: str
    # The usual meeting place, "" while staff have not set one.
    location: str = ""


@dataclass(frozen=True)
class PublicMeetings(Offer):
    """Meetings with a published agenda and a date."""

    # From the first day until the day before the second, in order.
    between: Callable[[Conn, date, date], list[PublicMeeting]]
    # The meeting with this ID, if it is one of them.
    find: Callable[[Conn, int], PublicMeeting | None]


class CityGathering(NamedTuple):
    """A meeting or event that the city holds somewhere."""

    title: str
    location: str
    # As staff typed them; "" when not given.
    start_time: str
    end_time: str
    day: date
    # A council or board meeting. Its location is the usual meeting place, "" while staff have not set one.
    meeting: bool = False


@dataclass(frozen=True)
class CityGatherings(Offer):
    """The city's meetings and events, so that nobody rents a room one of them is in."""

    from_several: ClassVar[bool] = True

    # Those from the first day to the last, public or not. With no last day, all that are to come.
    between: Callable[[Conn, date, date | None], list[CityGathering]]


@dataclass(frozen=True)
class FacilityRentals(Offer):
    """What is rented, for whoever schedules a meeting or event."""

    # One line for each approved rental of the place at that day and these typed times.
    overlapping: Callable[[Conn, str, date, str, str], list[str]]
    # One line for each approved rental of any place that day, for a meeting whose place is not set.
    that_day: Callable[[Conn, date], list[str]]


@dataclass(frozen=True)
class Bookings:
    """What the city calendar shows of the rentals in one month. ``items`` are lines of the calendar."""

    facilities: list[dict] = field(default_factory=list)
    booked_slots: list[dict] = field(default_factory=list)
    items: list[dict] = field(default_factory=list)
    # Lines for the hours the city itself has a facility; the calendar shows those nothing else on it explains.
    held: list[dict] = field(default_factory=list)


@dataclass(frozen=True)
class PublicBookings(Offer):
    """What the city rents and when it is booked, as the public may see it."""

    # From the first day until the day before the second. Empty while facility reservations are switched off.
    between: Callable[[Conn, date, date], Bookings]


class SoldPermit(NamedTuple):
    permit_type_id: int
    use_name: str
    description: str
    holder_name: str
    holder_email: str
    holder_phone: str
    address: str
    accepted_terms: bool
    answers: dict
    price_cents: int
    payment_method: str
    payment_ref: str
    # What was bought, such as "Spot reservation". It is kept on the fee entries and the permit's history.
    source: str
    expires_on: date


class IssuePermit(Protocol):
    def __call__(self, conn: Conn, sold: SoldPermit, *, actor: str) -> int | None: ...


class RevokePermit(Protocol):
    def __call__(
        self, conn: Conn, permit_id: int | None, *, actor: str, refund_cents: int, method: str, reference: str, source: str
    ) -> None: ...


@dataclass(frozen=True)
class PaidBills(Offer):
    """Something that goes on once a bill is paid, such as a renewal whose fee is on that bill."""

    from_several: ClassVar[bool] = True
    # Takes the bill's reference number and who recorded the payment, "stripe" for one made online. It runs in the
    # payment's transaction for every bill that is paid, and must not ask anything.
    go_on: Callable[[Conn, str, str], None]
    # Takes the bill's reference number, and locks what `go_on` changes. Called before the bill is locked.
    lock: Callable[[Conn, str], None]


@dataclass(frozen=True)
class PermitSales(Offer):
    """Permits that come with a purchase, such as a rental."""

    # Returns the permit's ID, or None when its type no longer exists.
    issue: IssuePermit
    # Does nothing when there is no permit.
    revoke: RevokePermit
    type_exists: Callable[[Conn, int], bool]
    # The ID and name of each type that can be chosen.
    active_types: Callable[[Conn], list[Row]]


@dataclass(frozen=True)
class CityDepartments(Offer):
    """The city's departments."""

    # The names in the public staff directory, in no order.
    published: Callable[[Conn], list[str]]


class AddressRecord(NamedTuple):
    """A property or a customer the city already has at an address."""

    address: str
    name: str
    # What it is, such as "Utility account".
    label: str


@dataclass(frozen=True)
class AddressRecords(Offer):
    """What a module knows about addresses, to help staff check one. """

    from_several: ClassVar[bool] = True

    # The records whose address starts with one of these house numbers.
    by_house_number: Callable[[Conn, list[str]], list[AddressRecord]]


class SearchContractors(Protocol):
    def __call__(self, conn: Conn, text: str, status: str, *, limit: int) -> list[Row]: ...


class SearchPrograms(Protocol):
    def __call__(self, conn: Conn, words: list[str], program_type: str, status: str, *, limit: int) -> list[Row]: ...


@dataclass(frozen=True)
class LicensingRecords(Offer):
    """The contractors and recurring inspection programs that permits refer to, for the module that manages them.

    What is saved is given by the names of the fields on the screens, and refused as it is there. Each change is saved
    on a connection of its own, with its audit entry, and returns the record.
    """

    search_contractors: SearchContractors
    # The ID of the contractor with this license number. Raises an HTTPException when there is none.
    contractor_id: Callable[[str], int]
    add_contractor: Callable[[dict[str, Any], dict], dict]
    edit_contractor: Callable[[int, dict[str, Any], dict], dict]
    search_programs: SearchPrograms
    add_program: Callable[[dict[str, Any], dict], dict]
    record_inspection: Callable[[int, dict[str, Any], dict], dict]
