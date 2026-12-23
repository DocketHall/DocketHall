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

    AUTH_SCHEMA = 424242
    AUTH_BOOTSTRAP = 424243
    PERMITS_SCHEMA = 424244
    CODIFICATION_SCHEMA = 424245
    REGISTRY_SCHEMA = 424246
    RECORDS_SCHEMA = 424247
    COMPLAINTS_SCHEMA = 424248
    INTEGRATIONS_SCHEMA = 424249
    FORMS_SCHEMA = 424250
    PAGES_SCHEMA = 424251
    AGENDAS_SCHEMA = 424252
    CALENDAR_SCHEMA = 424253
    NOTICES_SCHEMA = 424254
    PAYMENTS_SCHEMA = 424255
    UTILITIES_SCHEMA = 424256
    DIRECTORY_SCHEMA = 424257
    BLOG_SCHEMA = 424258
    SLA_SCHEMA = 424259
    NOTIFICATIONS_SCHEMA = 424260
    AUDIT_SCHEMA = 424261
    SITE_SETTINGS_SCHEMA = 424262
    DOCS_SCHEMA = 424298
    TENANCY_SCHEMA = 424299
    MIGRATIONS_RUN = 424300
    PDF_COMPANIONS_SCHEMA = 424310
    AI_CONFIG_WRITE = 424390
    SCHEDULED_PUBLISH = 88001
    DAILY_JOBS = 88002
    STARTUP = 88003
