"""Response models (``app.answers``): the public ones send only listed fields, and none may take input.

The security guard does not bound their strings, so none may be a request body.
"""

import typing

from fastapi.datastructures import DefaultPlaceholder
from fastapi.routing import APIRoute, iter_route_contexts
from pydantic import BaseModel

from app.answers import Answer, PublicAnswer
from app.main import app
from app.payments.models import PublicBillOut

from tests.support.paths import REPO

# These answer in the words of the Model Context Protocol, which the web app does not use.
OTHER_PROTOCOL = """
POST /api/mcp
GET /api/mcp
DELETE /api/mcp
"""

# Listed with the public ones, but what they answer is not only for the public. The platform ones need the hosting
# provider's token. The upload also answers staff with the whole case, so its handler filters what others get
# through the public models.
NOT_ONLY_PUBLIC = """
GET /api/platform/tenants
POST /api/platform/tenants
PATCH /api/platform/tenants/{slug}
POST /api/complaints/{complaint_id}/documents
"""

# Open to residents as well as staff, about things that are not their own.
ALSO_PUBLIC = """
POST /api/agendas/public/{agenda_id}/comments
GET /api/modules
"""


def _listed(text: str) -> set[str]:
    return {line.strip() for line in text.splitlines() if line.strip()}


def _open_to_everyone() -> set[str]:
    table = (REPO / "tests" / "platform" / "route_access.txt").read_text()
    return _listed(table.split("[everyone] +token\n")[1].split("\n[")[0])


def _routes() -> dict:
    """``"GET /path"`` to the route as the app serves it. Included routers are not in ``app.routes``."""
    return {
        f"{method} {context.path_format}": context
        for context in iter_route_contexts(app.routes)
        if isinstance(context.original_route, APIRoute)
        for method in context.methods
    }


def _sends_json(route) -> bool:
    """False for a file, a page, a stream or nothing: the route has a response class for it, or a status without a body."""
    return isinstance(route.response_class, DefaultPlaceholder) and route.status_code != 204


def _public() -> set[str]:
    """The routes whose whole answer anyone may read."""
    return (_open_to_everyone() | _listed(ALSO_PUBLIC)) - _listed(NOT_ONLY_PUBLIC) - _listed(OTHER_PROTOCOL)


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


def test_every_json_endpoint_says_what_it_answers():
    """The web app's types come from this. A route that sends something else has a ``response_class`` for it."""
    missing = [
        key for key, route in sorted(_routes().items())
        if key not in _listed(OTHER_PROTOCOL) and _sends_json(route) and _holds_untyped(route.response_model or dict)
    ]
    assert not missing, f"Give these a response_model made of Answer (app/answers/__init__.py): {missing}"


def test_public_responses_send_only_listed_fields():
    routes = _routes()
    public = _public()
    assert len(public) > 100 and public <= set(routes), public - set(routes)
    problems = []
    for key in sorted(public):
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
        "created_at": "2026-01-02T00:00:00Z", "amount_paid": "$0.00", "late_fee_applied": False, "dispute_status": "",
        "line_items": [line], "statement_meta": {"cycle": "1", "customer_name": "Jane Doe"}, "payer_email": "jane@example.com", "balance_due": "$1.00",
    }).model_dump(exclude_unset=True)
    assert "payer_email" not in bill
    assert bill["line_items"] == [{"label": "WATER", "amount": "$1.00"}]
    assert bill["statement_meta"] == {"cycle": "1"}
