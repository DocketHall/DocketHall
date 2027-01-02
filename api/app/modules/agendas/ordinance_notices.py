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

"""The text of an ordinance's newspaper notices, made from the recorded dates so that they match the minutes."""
from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from typing import Any

from ...refusals import Refusal
from ...values.civic_time import clock_in_words
from ...values.dates import long_date


def _require(facts: dict[str, object]) -> None:
    if missing := [name for name, value in facts.items() if not value]:
        raise Refusal(f"Enter {' and '.join(missing)} first. The notice needs it.")


def _closing(settings: Mapping[str, Any], published_on: date | None) -> list[str]:
    paper = settings["official_newspaper"]
    the = "" if paper.lower().startswith("the ") else "the "
    when = f" on {long_date(published_on)}" if published_on else ""
    return [settings["ordinance_notice_closing"], f"Published in {the}{paper}{when}." if paper else ""]


def hearing_notice(o: Mapping[str, Any], settings: Mapping[str, Any]) -> str:
    place, clock = settings["meeting_location"], clock_in_words(settings["meeting_time"])
    _require({"the day of the hearing": o["hearing_on"], "the Meeting Location in Agenda Preferences": place,
              "the Meeting Time in Agenda Preferences": clock})
    about = f" It concerns {o['code_section']}." if o["code_section"] else ""
    return _joined(
        settings["city_name"], "NOTICE OF PUBLIC HEARING", o["title"],
        f"{settings['city_name']} will hold a public hearing on {long_date(o['hearing_on'])} at {clock} at {place} "
        f"on proposed Ordinance {o['number']}.{about}",
        o["summary"], "Everyone may attend and speak, or send written comments before the hearing.",
        *_closing(settings, o["hearing_notice_on"]),
    )


def adoption_notice(o: Mapping[str, Any], settings: Mapping[str, Any]) -> str:
    """The notice of an adopted ordinance: a summary that says where the full text is, or the head of the full text."""
    if o["publish_as"] != "summary":
        _require({"the day it was adopted": o["adopted_on"]})
        return _joined(
            settings["city_name"], f"ORDINANCE {o['number']}", o["title"], "[Put the full text of the ordinance here.]",
            f"Adopted on {long_date(o['adopted_on'])}.", *_closing(settings, o["published_on"]),
        )
    office = settings["office_address"]
    _require({"the day it was adopted": o["adopted_on"], "the summary": o["summary"],
              "the day the council approved publishing a summary": o["summary_approved_on"],
              "the city's Office Address": office})
    return _joined(
        settings["city_name"], f"SUMMARY OF ORDINANCE {o['number']}", o["title"],
        f"On {long_date(o['adopted_on'])}, {settings['city_name']} adopted Ordinance {o['number']}. {o['summary']}",
        "This is only a summary and not the full text of the ordinance. "
        f"The full text can be read at {' '.join(office.split())}, and is sent by email or mail on request.",
        *_closing(settings, o["published_on"]),
    )


def _joined(*parts: str) -> str:
    return "\n\n".join(part.strip() for part in parts if part and part.strip())
