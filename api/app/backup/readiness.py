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

"""Launch readiness checks."""
import logging
from fastapi import APIRouter, Depends

from ..auth.sessions import require_permission
from ..db import pool
from ..integrations import load_email_state
from . import queries
from .archive import load_backup_status
from .offsite import load_backup_policy
from ..registry import modules_shown
from ..site_settings.general import get_preferences_branding
from .answers import ReadinessOut
from .unreadable_secrets import unreadable_secrets

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/readiness", response_model=ReadinessOut, response_model_exclude_unset=True)
def get_launch_readiness(_: dict = Depends(require_permission("settings.manage"))):
    """Return live city launch & onboarding readiness checks."""

    branding = get_preferences_branding() or {}
    city_title_set = bool((branding.get("city_title") or "").strip())
    logo_set = bool(branding.get("has_city_logo"))

    with pool.connection() as conn:
        admin_row = queries.first_admin(conn)
        default_pw = bool(admin_row and admin_row[0])
        smtp_configured = load_email_state(conn)["configured"]
        policy, _secret = load_backup_policy(conn)
        offsite_failing = bool(policy.get("enabled") and policy.get("last_offsite_error"))
        backup_configured = bool(policy.get("enabled") or load_backup_status(conn)["reminder_days"] > 0)

        def _count(table: str) -> int:
            try:
                with conn.transaction():
                    return queries.count_rows(conn, table)
            except Exception:
                logger.warning("Could not count rows", exc_info=True)
                return 0

        unreadable = unreadable_secrets(conn)
        counts = {table: _count(table) for m in modules_shown() for table in m.content_tables}

    return {
        "checks": [
            {
                "id": "branding",
                "label": "City Title & Seal Configured",
                "done": city_title_set and logo_set,
                "route": "/app/preferences-general",
            },
            {
                "id": "password",
                "label": "Default Admin Password Changed",
                "done": not default_pw,
                "route": "/app/my-account",
            },
            {
                "id": "smtp",
                "label": "Outgoing SMTP Email Configured",
                "done": smtp_configured,
                "route": "/app/integrations",
            },
            {
                "id": "backup",
                "label": "Backup Reminder or Offsite S3 Schedule Set",
                "done": backup_configured and not offsite_failing,
                "problem": "The last offsite backup failed." if offsite_failing else "",
                "route": "/app/preferences-backup/offsite" if offsite_failing else "/app/preferences-backup",
            },
            *([{
                "id": "secrets",
                "label": "Saved Passwords and Keys Can Be Read",
                "done": False,
                "problem": f"The server's key does not open what is saved for: {', '.join(unreadable)}. Enter them again.",
                "route": "/app/integrations",
            }] if unreadable else []),
            {
                "id": "content",
                "label": "Public Content Ready (Agenda, Code, Blog, or Permits)",
                "done": sum(counts.values()) > 0,
                "route": "/app/preferences-backup",
            },
        ],
        "counts": counts,
    }
