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
"""The one place where a refused rule becomes an answer to a request."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from ..refusals import Refusal
from ..saving.ask_first import AskFirst


async def _answer(_request: Request, exc: Refusal) -> JSONResponse:
    content = {"detail": exc.detail}
    if isinstance(exc, AskFirst):
        content["question"] = exc.question
    return JSONResponse(status_code=exc.status_code, content=content, headers=exc.headers)


def answer_refusals(app: FastAPI) -> None:
    app.exception_handler(Refusal)(_answer)
