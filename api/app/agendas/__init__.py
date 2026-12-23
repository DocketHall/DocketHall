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

"""Staff agenda management and supporting document object storage."""
"""Agendas package."""
from fastapi import APIRouter

from .backlog import router as backlog_router
from .council_submissions import router as council_submissions_router
from .helpers import (
    DEFAULT_THEME_COLORS,
    validate_media,
    get_agenda_viewer_user,
    get_council_or_staff_user,
    get_staff_user,
)
from .item_documents import create_text_document, router as item_documents_router
from .items import router as items_router
from .models import (
    GeneralPreferencesIn,
    TextDocIn,
)
from .captions import router as captions_router
from .comments import router as comments_router
from .live_meeting import router as live_meeting_router
from .minutes import router as minutes_router
from .packets import document_router as document_compliance_router, router as packets_router
from .public_agenda import router as public_agenda_router
from .preferences import (
    delete_preferences_hero,
    delete_preferences_logo,
    get_preferences_branding,
    get_preferences_hero,
    get_preferences_logo,
    router as preferences_router,
    update_general_preferences,
    update_home_text,
    upload_preferences_hero,
    upload_preferences_logo,
)
from .routes import (
    router as core_router,
    run_scheduled_publishing,
)
from .schema import (
    CopySource,
    document_bucket,
    remove_storage_objects,
    document_storage,
    bootstrap,
)

router = APIRouter()
router.include_router(preferences_router, prefix="/api/agendas", tags=["agendas"])
router.include_router(backlog_router, prefix="/api/agendas", tags=["agendas"])
router.include_router(council_submissions_router, prefix="/api/agendas", tags=["agendas"])
router.include_router(core_router, prefix="/api/agendas", tags=["agendas"])
router.include_router(items_router, prefix="/api/agendas", tags=["agendas"])
router.include_router(item_documents_router, prefix="/api/agendas", tags=["agendas"])
router.include_router(packets_router, prefix="/api/agendas", tags=["agendas"])
for _part in (public_agenda_router, captions_router, comments_router, document_compliance_router, minutes_router):
    router.include_router(_part, prefix="/api/agendas", tags=["agendas"])
router.include_router(live_meeting_router, prefix="/api/agendas", tags=["agendas"])
