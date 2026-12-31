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

"""Sample data for a demo city."""
import logging
from fastapi import APIRouter, Depends

from ..audit import record_audit
from ..auth.config import require_not_demo_mode
from ..auth.sessions import require_admin
from ..db import pool
from ..registry import modules_shown
from .answers import SamplesAddedOut

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/seed-demo", response_model=SamplesAddedOut, response_model_exclude_unset=True)
def seed_demo_city_data(user: dict = Depends(require_admin)):
    """Idempotently populate realistic sample city data for evaluation and onboarding."""
    require_not_demo_mode("Seeding demo city data")
    created: dict[str, int] = {}
    with pool.connection() as conn:
        for module in modules_shown():
            if module.add_samples:
                try:
                    with conn.transaction():
                        created |= module.add_samples(conn, user["username"])
                except Exception:
                    logger.warning("Could not add the samples of %s", module.id, exc_info=True)

        added = ", ".join(f"{count} {kind.replace('_', ' ')}" for kind, count in created.items() if count)
        record_audit(user["username"], "backup.seed_demo", "system", "", "Loaded the sample city data. Added: " + (added or "nothing new"), conn=conn)
    return {"seeded": created}
