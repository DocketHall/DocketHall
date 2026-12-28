"""Response models (``app.answers``): the public ones send only listed fields, and none may take input.

The security guard does not bound their strings, so none may be a request body.
"""

import typing

from fastapi.routing import APIRoute, iter_route_contexts
from pydantic import BaseModel

from app.answers import Answer, PublicAnswer
from app.main import app
from app.payments.models import PublicBillOut

from tests.support.paths import REPO

# Public routes that send something other than JSON, or nothing.
NOT_JSON = """
POST /api/docs/feedback
GET /api/agendas/public/{agenda_id}/captions.vtt
GET /api/agendas/public/{agenda_id}/documents/{doc_id}/file
GET /api/agendas/public/{agenda_id}/minutes.pdf
GET /api/agendas/public/{agenda_id}/packet.pdf
GET /api/agendas/public/{agenda_id}/packet-print.pdf
GET /api/agendas/public/speaker-signups/cancel
POST /api/agendas/public/speaker-signups/cancel
POST /api/ai/public/command/stream
GET /api/auth/o365/callback
GET /api/auth/o365/confirmed
GET /api/auth/o365/login
GET /api/blog/public/categories/{category_id}/image
GET /api/blog/public/posts/{post_id}/image
GET /api/blog/rss.xml
GET /api/branding/hero
GET /api/branding/logo
GET /api/calendar/public/ics
GET /api/calendar/reservations/public/confirm
POST /api/calendar/reservations/public/confirm
GET /api/calendar/spots/public/confirm
POST /api/calendar/spots/public/confirm
GET /api/codification/images/{section_id}/{filename}
GET /api/codification/public/full.pdf
GET /api/codification/sections/{section_id}/pdf
GET /api/complaints/documents/{doc_id}/download
GET /api/gallery/public/photos/{photo_id}/image
GET /api/notices/public/{notice_id}/attachment
GET /api/pdf/public/archive/{source_type}/{source_id}/file
GET /api/payments/public/bills/{reference_number}/receipt.pdf
GET /api/public/performance.csv
GET /api/public/share-card
GET /api/records/public/files/{file_id}/download
GET /api/records/requests/public-download/{request_number}
GET /api/subscriptions/bulletins/{slug}
GET /api/subscriptions/confirm
POST /api/subscriptions/confirm
GET /api/subscriptions/unsubscribe
POST /api/subscriptions/unsubscribe
GET /api/permits/public/verify
"""

# JSON with no response model, and why.
NO_MODEL = """
GET /api/mcp
DELETE /api/mcp
GET /api/platform/tenants
POST /api/platform/tenants
PATCH /api/platform/tenants/{slug}
POST /api/complaints/{complaint_id}/documents
"""
# The platform ones need the hosting provider's token. The upload also answers staff with the whole
# case, so its handler filters what others get through the public models.

# Open to residents as well as staff, about things that are not their own.
ALSO_PUBLIC = """
POST /api/agendas/public/{agenda_id}/comments
GET /api/modules
"""


def _listed(text: str) -> set[str]:
    return {line.strip() for line in text.splitlines() if line.strip()}


def _open_to_everyone() -> set[str]:
    table = (REPO / "tests" / "platform" / "route_access.txt").read_text()
    return _listed(table.split("[everyone]")[1].split("\n[")[0])


def _routes() -> dict:
    """``"GET /path"`` to the route as the app serves it. Included routers are not in ``app.routes``."""
    return {
        f"{method} {context.path_format}": context
        for context in iter_route_contexts(app.routes)
        if isinstance(context.original_route, APIRoute)
        for method in context.methods
    }


def _models(annotation, seen: set | None = None) -> set:
    """Every model the annotation can hold, at any depth."""
    seen = set() if seen is None else seen
    if isinstance(annotation, type) and issubclass(annotation, BaseModel) and annotation not in seen:
        seen.add(annotation)
        for field in annotation.model_fields.values():
            _models(field.annotation, seen)
    for argument in typing.get_args(annotation):
        _models(argument, seen)
    return seen


def _holds_untyped(annotation) -> bool:
    """A bare ``Any``, ``dict`` or ``list``, which would send whatever it is given."""
    if annotation in (typing.Any, object, dict, list):
        return True
    return any(_holds_untyped(argument) for argument in typing.get_args(annotation))


# Free-form on purpose: what each readiness check reports, shown only to a local probe or an administrator.
FREE_FORM = {("ReadyOut", "checks")}


def test_no_route_reads_an_answer_model_from_a_request():
    taking = [
        f"{key}: {param.name}"
        for key, context in _routes().items()
        for param in context.dependant.body_params
        if any(issubclass(model, (Answer, PublicAnswer)) for model in _models(param.field_info.annotation))
    ]
    assert not taking, f"Use a bounded request model instead: {taking}"


def test_every_public_route_is_accounted_for():
    routes = _routes()
    public = _open_to_everyone() | _listed(ALSO_PUBLIC)
    assert len(public) > 100 and public <= set(routes), public - set(routes)
    unmodelled = public - _listed(NOT_JSON) - _listed(NO_MODEL)
    missing = sorted(key for key in unmodelled if routes[key].response_model is None)
    assert not missing, f"Give these a PublicAnswer response model: {missing}"


def test_public_responses_send_only_listed_fields():
    routes = _routes()
    problems = []
    for key in sorted(_open_to_everyone() | _listed(ALSO_PUBLIC)):
        for model in _models(routes[key].response_model):
            if not issubclass(model, PublicAnswer) or model.model_config.get("extra") != "ignore":
                problems.append(f"{key}: {model.__name__} lets extra keys through")
            problems += [
                f"{key}: {model.__name__}.{name} is not typed"
                for name, field in model.model_fields.items()
                if _holds_untyped(field.annotation) and (model.__name__, name) not in FREE_FORM
            ]
    assert not problems, problems


def test_a_key_that_is_not_listed_is_not_sent():
    line = {"label": "WATER", "amount": "$1.00", "internal_rate_code": "R7"}
    bill = PublicBillOut.model_validate({
        "id": 1, "reference_number": "UT-1", "bill_type": "utility", "account_number": "A-1", "service_address": "1 Main",
        "description": "Water", "amount_due": "$1.00", "due_date": None, "payment_status": "unpaid", "paid_at": None,
        "created_at": None, "amount_paid": "$0.00", "late_fee_applied": False, "dispute_status": "",
        "line_items": [line], "statement_meta": {"cycle": "1", "customer_name": "Jane Doe"}, "payer_email": "jane@example.com", "balance_due": "$1.00",
    }).model_dump(exclude_unset=True)
    assert "payer_email" not in bill
    assert bill["line_items"] == [{"label": "WATER", "amount": "$1.00"}]
    assert bill["statement_meta"] == {"cycle": "1"}
