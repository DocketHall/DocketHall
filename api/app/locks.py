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

"""Central registry of PostgreSQL advisory lock keys."""
from enum import IntEnum


class AdvisoryLock(IntEnum):
    """Unique 64-bit integer keys for cluster-wide pg_advisory_xact_lock()."""

    TENANCY_SCHEMA = 424299
    CITY_TABLES = 424300
    AI_CONFIG_WRITE = 424390
    SCHEDULED_PUBLISH = 88001
    DAILY_JOBS = 88002
    STARTUP = 88003
