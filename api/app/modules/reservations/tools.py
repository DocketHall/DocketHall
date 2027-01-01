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


"""What the assistant can do with this module. The work is in ``handlers.py``."""

from ...values.civic_time import clock_in_words
from ...values.dates import in_words
from ...registry.module_parts import AssistantTool, PublicSection
from ...registry.tool_helpers import rest_action
from . import handlers


def _create_facility_reservation_title(a: dict) -> str:
    t_range = f" ({clock_in_words(a.get('start_time', ''))} to {clock_in_words(a.get('end_time', ''))})" if a.get("start_time") or a.get("end_time") else ""
    return f"Create reservation request for '{a.get('facility_name', '')}' on {in_words(a.get('event_date'))}{t_range}"


TOOLS: list[AssistantTool] = [
    AssistantTool(
        name="list_facility_reservations",
        description="List or search municipal facility reservations by reservation number, facility name, event title, or requester.",
        handler=handlers.list_facility_reservations_tool,
        permissions=("calendar.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Optional search keyword"},
                "status": {"type": "STRING", "description": "Optional status ('pending', 'approved', 'declined', 'cancelled', or 'unconfirmed' while the emailed link is unopened)"},
            },
        },
        changes_data=False,
        features=("reservations",),
    ),
    AssistantTool(
        name="list_facilities",
        description="List available reservable municipal facilities (parks, pavilions, halls) their fees and the deposit paid on top of a fee.",
        handler=handlers.list_facilities_tool,
        permissions=(),
        parameters={"type": "OBJECT", "properties": {}},
        changes_data=False,
        features=("reservations",),
        public=True,
        public_section=PublicSection("reservations", staff=("calendar.manage",)),
    ),
    AssistantTool(
        name="create_facility",
        description="Add a new reservable municipal facility (only after the user confirms they want to create it).",
        action=rest_action("create_facility", handlers.create_facility_tool),
        permissions=("calendar.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "name": {"type": "STRING", "description": "Facility name (e.g. 'Oak Park Pavilion')"},
                "description": {"type": "STRING", "description": "Optional description"},
                "daily_fee": {"type": "STRING", "description": "Optional daily fee: an amount (e.g. '$50.00')"},
                "hourly_fee": {"type": "STRING", "description": "Optional hourly fee: an amount for each hour ('$25') or a formula ('$150 + $100 per hour')"},
                "hour_rounding": {"type": "STRING", "enum": ["exact", "up"], "description": "What part of an hour costs: 'exact' for that part of the price, 'up' for a whole hour. Defaults to 'exact'"},
                "capacity": {"type": "STRING", "description": "Optional number of people who fit, digits only (e.g. '60')"},
            },
            "required": ["name"],
        },
        features=("reservations",),
        title=lambda a: f"Add reservable facility '{a.get('name', '')}'",
        defaults={"daily_fee": "$0.00"},
        audience=lambda _a: "Public: people can request this facility as soon as you confirm.",
    ),
    AssistantTool(
        name="create_facility_reservation",
        description="Create a municipal facility reservation request (e.g. park pavilion or hall booking).",
        action=rest_action("create_facility_reservation", handlers.create_facility_reservation_tool),
        permissions=("calendar.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "facility_name": {"type": "STRING", "description": "Exact facility name from list_facilities (e.g. 'Oak Park Pavilion')"},
                "event_date": {"type": "STRING", "description": "Event date YYYY-MM-DD"},
                "event_title": {"type": "STRING", "description": "Optional event title or purpose"},
                "requester_name": {"type": "STRING", "description": "Who asks for the reservation"},
                "start_time": {"type": "STRING", "description": "Start time for an hourly rental, 24-hour HH:MM such as '15:00'. Leave both times out for the whole day"},
                "end_time": {"type": "STRING", "description": "End time for an hourly rental, 24-hour HH:MM"},
                "requester_email": {"type": "STRING", "description": "Their email address. An email address or a phone number is required"},
                "requester_phone": {"type": "STRING", "description": "Their phone number"},
                "notes": {"type": "STRING", "description": "Optional notes"},
            },
            "required": ["facility_name", "event_date", "requester_name"],
        },
        features=("reservations",),
        open_in_demo=True,
        title=_create_facility_reservation_title,
        prepare=handlers.name_facility,
    ),
    AssistantTool(
        name="decide_facility_reservation",
        description="Approve, decline, or cancel a facility reservation, or restore a declined or cancelled one to the status it had.",
        action=rest_action("decide_facility_reservation", handlers.decide_facility_reservation_tool),
        permissions=("calendar.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "reservation_id": {"type": "INTEGER", "description": "Reservation ID from list_facility_reservations"},
                "status": {"type": "STRING", "description": "'approved', 'declined' or 'cancelled', or 'restored' to bring back a declined or cancelled one"},
                "staff_notes": {"type": "STRING", "description": "Optional private note. Only staff see it"},
                "message_to_renter": {"type": "STRING", "description": "Optional message to the person who asked, sent in the email about the new status"},
            },
            "required": ["reservation_id", "status"],
        },
        features=("reservations",),
        title=lambda a: f"Set reservation #{a.get('reservation_id', '')} to '{a.get('status', '')}'",
    ),
]
