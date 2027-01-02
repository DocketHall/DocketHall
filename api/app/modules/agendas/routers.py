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
"""All the routes of agendas, in the order they are matched."""
from fastapi import APIRouter

from .backlog import router as backlog_router
from .council_submissions import router as council_submissions_router
from .decisions import router as decisions_router
from .document_numbers import router as document_numbers_router
from .document_edits import router as document_edits_router
from .item_documents import router as item_documents_router
from .item_filing import router as item_filing_router
from .item_updates import router as item_updates_router
from .items import router as items_router
from .board_addresses import router as board_addresses_router
from .board_editors import router as board_editors_router
from .captions import router as captions_router
from .comments import router as comments_router
from .live_meeting import router as live_meeting_router
from .member_notes import router as member_notes_router
from .minutes import router as minutes_router
from .past_meetings import router as past_meetings_router
from .past_publishing import router as past_publishing_router
from .motions import router as motions_router
from .packets import document_router as document_compliance_router, router as packets_router
from .public_agenda import router as public_agenda_router
from .ordinances import router as ordinances_router
from .preferences import router as preferences_router
from .cancelling import router as cancelling_router
from .late_items import router as late_items_router
from .next_meeting import router as next_meeting_router
from .readiness import router as readiness_router
from .routes import router as core_router
from .shared_votes import router as shared_votes_router
from .submission_documents import router as submission_documents_router
from .submission_review import router as submission_review_router
from .uploaded_pdfs import router as uploaded_pdfs_router

router = APIRouter()
router.include_router(preferences_router, prefix="/api/agendas", tags=["agendas"])
router.include_router(backlog_router, prefix="/api/agendas", tags=["agendas"])
for _part in (council_submissions_router, submission_documents_router, submission_review_router):
    router.include_router(_part, prefix="/api/agendas", tags=["agendas"])
# Before the routes with an agenda's number, which would take "next-meeting" for one.
for _part in (board_addresses_router, board_editors_router, decisions_router, document_numbers_router, ordinances_router, next_meeting_router, past_meetings_router, past_publishing_router, readiness_router, late_items_router, cancelling_router):
    router.include_router(_part, prefix="/api/agendas", tags=["agendas"])
router.include_router(core_router, prefix="/api/agendas", tags=["agendas"])
router.include_router(items_router, prefix="/api/agendas", tags=["agendas"])
router.include_router(item_updates_router, prefix="/api/agendas", tags=["agendas"])
router.include_router(motions_router, prefix="/api/agendas", tags=["agendas"])
router.include_router(shared_votes_router, prefix="/api/agendas", tags=["agendas"])
for _part in (item_documents_router, item_filing_router, document_edits_router, packets_router, uploaded_pdfs_router):
    router.include_router(_part, prefix="/api/agendas", tags=["agendas"])
for _part in (public_agenda_router, captions_router, comments_router, document_compliance_router, minutes_router, member_notes_router):
    router.include_router(_part, prefix="/api/agendas", tags=["agendas"])
router.include_router(live_meeting_router, prefix="/api/agendas", tags=["agendas"])
