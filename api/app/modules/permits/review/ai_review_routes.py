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

"""The assistant's checks of a permit, for staff. This is the one place where permits use the assistant."""

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from ....ai_assistant import staff_reports
from ....auth.sessions import require_permission
from ....registry import is_feature_enabled, is_module_enabled
from . import ai_reviews
from ..staff_answers import AiStateOut, EvaluationOut

ASSISTANT = "ai_assistant"

router = APIRouter(prefix="/api/ai/permits", tags=["ai"])


class PermitEvaluateIn(BaseModel):
    check_type: str = Field(..., max_length=32, pattern="^(completeness|code_check)$")


@router.get("/{permit_id}/reviews", response_model=AiStateOut, response_model_exclude_unset=True)
def list_permit_ai_reviews(permit_id: int, _: dict = Depends(require_permission("permits.manage"))):
    if not is_module_enabled(ASSISTANT):
        off = dict.fromkeys(ai_reviews.CHECKS, False)
        return {"enabled": False, "configured": False, "checks": off, "reviews": [], "up_to_date": off}
    return {
        "enabled": True,
        "configured": staff_reports.has_key(),
        "checks": {key: is_feature_enabled(ASSISTANT, check.feature) for key, check in ai_reviews.CHECKS.items()},
        **ai_reviews.list_reviews(permit_id),
    }


def _evaluate(permit_id: int, check_type: str, user: dict) -> dict:
    return ai_reviews.evaluate(
        permit_id, check_type, user, staff_reports.write_report,
        read_documents=is_feature_enabled(ASSISTANT, "permit_document_reading"),
    )


@router.post("/{permit_id}/evaluate", response_model=EvaluationOut, response_model_exclude_unset=True)
async def evaluate_permit_ai(
    permit_id: int,
    body: PermitEvaluateIn,
    user: dict = Depends(require_permission("permits.manage")),
):
    # audit-exempt: ai_reviews.evaluate calls record_audit()
    staff_reports.require_ai_module_enabled()
    check = ai_reviews.CHECKS[body.check_type]
    if not is_feature_enabled(ASSISTANT, check.feature):
        raise HTTPException(status_code=403, detail=f"{check.name} is disabled in Modules -> Ask City Hall (AI).")
    staff_reports.check_staff_question_limit(user)
    with staff_reports.place_for_staff():
        return await run_in_threadpool(_evaluate, permit_id, body.check_type, user)
