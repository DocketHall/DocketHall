"""`Answer` models describe responses. The security guard does not bound their strings, so none may take input."""

from fastapi.routing import APIRoute

from app.answers import Answer
from app.main import app


def _holds_answer(annotation) -> bool:
    if isinstance(annotation, type) and issubclass(annotation, Answer):
        return True
    return any(_holds_answer(arg) for arg in getattr(annotation, "__args__", ()))


def test_no_route_reads_an_answer_model_from_a_request():
    taking = [
        f"{route.path}: {param.name}"
        for route in app.routes
        if isinstance(route, APIRoute)
        for param in route.dependant.body_params
        if _holds_answer(param.field_info.annotation)
    ]
    assert not taking, f"Use a bounded request model instead: {taking}"
