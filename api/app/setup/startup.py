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

from .. import integrations, registry, sla, tenancy, upgrade_check
from ..credentials import crypto
from ..middleware import body_guard
from ..schema_changes import server_tables
from . import new_city
from ..ai_assistant import catalog
from ..backup.unreadable_secrets import log_unreadable_secrets
from ..auth import platform_support
from ..auth.config import is_demo_mode
from ..auth.schema import delete_expired_sessions, issue_first_password
from ..db import advisory_lock, open_pool, pool, tenant_state, wait_for_database
from ..env import settings as env_settings
from ..db.locks import AdvisoryLock
from ..modules import register_builtin_modules
from ..db.rows import Conn
from ..site_settings.queries import set_first_city_title

logger = logging.getLogger(__name__)
register_builtin_modules()
catalog.refuse_modules_that_reuse_a_name()


def bootstrap_tenant_schema(slug: str, schema: str) -> None:
    """Set up a new city, or bring an existing one up to date. When something fails, nothing has changed."""
    modules = registry.get_all_registered_modules()
    with tenancy.tenant_context(slug, schema), pool.connection() as conn, conn.transaction():
        new_city.bring_up_to_date(conn, modules)
        _at_every_start(conn, modules)


def _at_every_start(conn: Conn, modules: list[registry.CivicModule]) -> None:
    """What depends on the modules in the app, on the server's settings or on the time."""
    registry.add_missing_modules(conn)
    sla.add_missing_rules(conn)
    integrations.apply_server_mail_settings(conn)
    delete_expired_sessions(conn)
    log_unreadable_secrets(conn, tenancy.get_current_tenant_slug())
    if is_demo_mode():
        for module in modules:
            if module.add_demo_data:
                module.add_demo_data(conn)


tenancy.register_schema_bootstrapper(bootstrap_tenant_schema)
tenancy.register_city_namer(set_first_city_title)
tenancy.register_first_password_issuer(issue_first_password)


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


def _bring_cities_up_to_date() -> None:
    """A city that cannot be brought up to date is closed until the next start; the others open."""
    tenant_state.open_all_again()
    cities = tenancy.all_cities()
    failed: Exception | None = None
    for slug, schema in cities:
        try:
            bootstrap_tenant_schema(slug, schema)
        except Exception as exc:
            logger.exception("City %s could not be brought up to date. Nothing in it was changed, and it stays closed", slug)
            tenant_state.set_aside(slug)
            failed = exc
    # With every city closed there is nothing to open, and Docker puts the earlier version back.
    if failed and len(tenant_state.cities_set_aside()) == len(cities):
        raise failed


def prepare() -> None:
    """Check the settings, open the database and bring every city's tables up to date."""
    env_settings.validate()
    crypto.check_key()
    platform_support.log_missing_second_factor()
    body_guard.configure_upload_spool()
    wait_for_database()
    # Before the pool opens, which takes over the tables for the app's own login.
    upgrade_check.refuse_earlier_version()
    open_pool()
    with _one_process_at_a_time():
        server_tables.bring_up_to_date()
        platform_support.forget_expired_tokens()
        _bring_cities_up_to_date()
