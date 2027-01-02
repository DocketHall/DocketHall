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

"""Form and poll endpoints: answering them, and the staff screens.

Each checks the request and the permission, and records staff changes. The rules are in ``questions``, ``polls``,
``answering``, ``definitions`` and ``submissions``, and the SQL in ``queries``.
"""
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request
from fastapi.responses import Response

from ....audit import record_event
from ....auth.config import require_not_demo_mode
from ....auth.sessions import current_user, in_person, require_permission
from .answers import ClosedFormOut, FormReceiptOut, PublicFormOut
from ....registry import require_public_card_enabled
from . import answering, definitions, submissions
from .models import FormIn, FormPatch, FormSubmitIn, SubmissionPatch
from ....pdf.file_names import named_for_title
from ....answers import DeletedOut
from .staff_answers import StaffFormOut, FormSubmissionOut, SavedSubmissionOut

router = APIRouter(prefix="/api/forms", tags=["forms"])


def _download(content: bytes, media_type: str, disposition: str) -> Response:
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": disposition,
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/public", dependencies=[Depends(require_public_card_enabled("forms"))], response_model=list[PublicFormOut], response_model_exclude_unset=True)
def list_public_forms():
    return definitions.public_forms()


@router.get("/public/{form_id}/closed", dependencies=[Depends(require_public_card_enabled("forms"))], response_model=ClosedFormOut)
def get_closed_form(form_id: Annotated[str, Path(max_length=100)]):
    """`form_id` is its number, or its name in the address."""
    return definitions.closed_form(form_id)


@router.post("/public/{form_id}/submit", status_code=201, dependencies=[Depends(require_public_card_enabled("forms"))], response_model=FormReceiptOut, response_model_exclude_unset=True)
def submit_public_form(form_id: int, body: FormSubmitIn, request: Request):
    return answering.submit(form_id, body, in_person(current_user(request)), request=request)


@router.get("", response_model=list[StaffFormOut], response_model_exclude_unset=True)
def list_all_forms(_: dict = Depends(require_permission("forms.manage"))):
    return definitions.all_forms()


@router.post("", status_code=201, response_model=StaffFormOut, response_model_exclude_unset=True)
def create_form(body: FormIn, user: dict = Depends(require_permission("forms.manage"))):
    require_not_demo_mode("Creating forms")
    # audit-exempt: definitions.create calls record_audit()
    return definitions.create(body, user["username"])


@router.patch("/{form_id}", response_model=StaffFormOut, response_model_exclude_unset=True)
def update_form(form_id: int, body: FormPatch, user: dict = Depends(require_permission("forms.manage"))):
    # audit-exempt: definitions.update calls record_audit()
    return definitions.update(form_id, body, user)


@router.delete("/{form_id}", response_model=DeletedOut, response_model_exclude_unset=True)
def delete_form(form_id: int, user: dict = Depends(require_permission("forms.manage"))):
    require_not_demo_mode("Deleting forms")
    # audit-exempt: delete calls record_audit()
    definitions.delete(form_id, user["username"])
    return {"deleted": True, "id": form_id}


@router.get("/{form_id}/submissions", response_model=list[FormSubmissionOut], response_model_exclude_unset=True)
def list_form_submissions(
    response: Response,
    form_id: int,
    limit: int = Query(300, ge=1, le=500),
    offset: int = Query(0, ge=0),
    _: dict = Depends(require_permission("forms.manage")),
):
    return submissions.page_of(form_id, response, limit, offset)


@router.patch("/submissions/{sub_id}", response_model=SavedSubmissionOut, response_model_exclude_unset=True)
def update_submission(sub_id: int, body: SubmissionPatch, user: dict = Depends(require_permission("forms.manage"))):
    require_not_demo_mode("Updating form submissions")
    # audit-exempt: update calls record_audit()
    return submissions.update(sub_id, body, user["username"])


@router.get("/{form_id}/submissions.csv", response_class=Response)
def export_submissions_csv(form_id: int, user: dict = Depends(require_permission("forms.manage"))):
    return submissions.as_csv(form_id, user["username"])


@router.get("/submissions/{sub_id}/pdf", response_class=Response)
def get_submission_pdf(sub_id: int, user: dict = Depends(require_permission("forms.manage"))):
    content, title = submissions.as_pdf(sub_id)
    record_event(
        user["username"],
        "form.submission_pdf",
        "city_form_submissions",
        str(sub_id),
        f"Exported submission #{sub_id} PDF for '{title}'",
    )
    return _download(content, "application/pdf", named_for_title(content, f"submission-{sub_id}"))
