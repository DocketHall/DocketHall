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

"""The bases of the response models.

``PublicAnswer`` is for what anyone may read without being staff. Only its listed fields are sent, so
a column added to a table later is not published until someone adds it here. Every object inside it
must be a ``PublicAnswer`` too.

``Answer`` is for signed-in endpoints. The web app's types are made from it. A test fails when an endpoint answers
something else than its model says, or a field that the model does not list. In use the answer is sent as it is and
the difference is logged: a wrong model must not keep somebody from their work.

Routes with either set ``response_model_exclude_unset=True``, so no field is added. The fields carry
no length limits: those guard what callers send, and on an
answer a limit would turn a long stored value into a server error. ``scripts/security_guard.py``
checks only models that subclass ``BaseModel`` in their own file, so it does not ask for them here.
Never use these bases for a request body.
"""

from __future__ import annotations

import logging
from typing import Any, ClassVar, Self

from pydantic import BaseModel, ConfigDict, ModelWrapValidatorHandler, ValidationError, model_validator

logger = logging.getLogger(__name__)

# The default of a field that some answers do not have. It is never sent, so ``None`` need not be one of its types.
LEFT_OUT: Any = None


def _describe(schema: dict[str, Any], model: type[Answer]) -> None:
    """An unlisted field is let through but not described: the web app may only read those that are listed."""
    if not model.may_have_more:
        schema.pop("additionalProperties", None)


class Answer(BaseModel):
    model_config = ConfigDict(extra="allow", json_schema_extra=_describe)

    # On in the tests.
    strict: ClassVar[bool] = False
    # For an answer that a city's own modules add to.
    may_have_more: ClassVar[bool] = False

    @model_validator(mode="wrap")
    @classmethod
    def _send_as_it_is(cls, value: Any, check: ModelWrapValidatorHandler[Self]) -> Self:
        try:
            answer = check(value)
        except ValidationError as exc:
            if Answer.strict or not isinstance(value, dict):
                raise
            wrong = ", ".join(".".join(map(str, e["loc"])) for e in exc.errors(include_input=False, include_url=False))
            logger.warning("An answer is not what %s says: %s", cls.__name__, wrong)
            return cls.model_construct(**value)
        if Answer.strict and answer.model_extra and not cls.may_have_more:
            raise ValueError(f"{cls.__name__} does not list {', '.join(answer.model_extra)}")
        return answer


class OkOut(Answer):
    ok: bool


class DeletedOut(Answer):
    deleted: bool
    id: int | None = None


class PublicAnswer(BaseModel):
    model_config = ConfigDict(extra="ignore")


class NoFields(PublicAnswer):
    """An object the public is shown nothing of: a key that stays for the screens, empty."""


# One stored value inside otherwise free-form JSON: never an object or a list.
Scalar = str | int | float | bool | None
