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

"""What the web and worker processes both do before they start: check the settings and set up each city."""

from collections.abc import Iterator
from contextlib import contextmanager
import logging
import time

from . import (
    audit,
    body_guard,
    docs,
    integrations,
    job_runs,
    migrations,
    notifications,
    payments,
    rate_limit,
    registry,
    sla,
    subscriptions,
    tenancy,
)
from .auth import schema as auth_schema
from .db import advisory_lock, open_pool
from .env import settings as env_settings
from .locks import AdvisoryLock
from .modules import register_builtin_modules
from .site_settings import schema as site_settings_schema
from .site_settings.queries import set_first_city_title
from .pdf_accessibility import companions as pdf_companions

logger = logging.getLogger(__name__)
register_builtin_modules()


def bootstrap_tenant_schema(slug: str, schema: str) -> None:
    with tenancy.tenant_context(slug, schema):
        site_settings_schema.bootstrap()
        auth_schema.bootstrap()
        audit.bootstrap()
        job_runs.bootstrap()
        integrations.bootstrap()
        sla.bootstrap()
        payments.bootstrap()
        subscriptions.bootstrap()
        docs.bootstrap()
        notifications.bootstrap()
        registry.bootstrap()
        pdf_companions.bootstrap()
        for mod in registry.get_all_registered_modules():
            mod.bootstrap()
        migrations.run_migrations(registry.module_migrations())


tenancy.register_schema_bootstrapper(bootstrap_tenant_schema)
tenancy.register_city_namer(set_first_city_title)


@contextmanager
def _one_process_at_a_time() -> Iterator[None]:
    """The web server and the worker start together; they must not change the tables at the same time."""
    while True:
        with advisory_lock(AdvisoryLock.STARTUP) as acquired:
            if acquired:
                yield
                return
        logger.warning("Waiting for another process to finish setting up the database")
        time.sleep(2)


def prepare() -> None:
    """Check the settings, open the database and bring every city's tables up to date."""
    env_settings.validate()
    body_guard.configure_upload_spool()
    open_pool()
    with _one_process_at_a_time():
        tenancy.bootstrap()
        rate_limit.ensure_shared_schema()
        for slug, schema in tenancy.all_cities():
            bootstrap_tenant_schema(slug, schema)
