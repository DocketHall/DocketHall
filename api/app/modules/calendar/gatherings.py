"""City events as other features see them: a place that is in use."""
from __future__ import annotations

from datetime import date

from ...offers import CityGathering, CityGatherings
from ...rows import Conn
from . import queries


def _on(conn: Conn, day: date) -> list[CityGathering]:
    return [CityGathering(r["title"], r["location"], r["start_time"], r["end_time"]) for r in queries.events_on(conn, day)]


CITY_GATHERINGS = CityGatherings(on=_on)
