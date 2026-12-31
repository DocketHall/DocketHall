"""City events as other features see them: a place that is in use."""
from __future__ import annotations

from datetime import date

from ...registry.offers import CityGathering, CityGatherings
from ...db.rows import Conn
from . import queries


def _between(conn: Conn, first: date, last: date | None) -> list[CityGathering]:
    return [
        CityGathering(r["title"], r["location"], r["start_time"], r["end_time"], r["event_date"])
        for r in queries.events_between(conn, first, last)
    ]


CITY_GATHERINGS = CityGatherings(between=_between)
