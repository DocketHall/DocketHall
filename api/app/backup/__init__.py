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


"""Full backup export/import, offsite S3 snapshots, retention, readiness, and demo seed."""
from fastapi import APIRouter

from .archive import router as archive_router
from .demo import router as demo_router
from .export import build_backup_zip
from .offsite import (
    router as offsite_router,
    run_retention_policies,
    run_scheduled_offsite_backup,
)
from .readiness import router as readiness_router
from .storage_admin import retry_failed_removals, router as storage_admin_router
from .tables import BACKUP_FORMAT, get_export_tables

router = APIRouter()
router.include_router(archive_router, prefix="/api/backup", tags=["backup"])
router.include_router(offsite_router, prefix="/api/backup", tags=["backup"])
router.include_router(readiness_router, prefix="/api/backup", tags=["backup"])
router.include_router(demo_router, prefix="/api/backup", tags=["backup"])
router.include_router(storage_admin_router, prefix="/api/backup", tags=["backup"])

__all__ = [
    "BACKUP_FORMAT",
    "build_backup_zip",
    "get_export_tables",
    "retry_failed_removals",
    "router",
    "run_retention_policies",
    "run_scheduled_offsite_backup",
]
