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

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from psycopg_pool import PoolTimeout

from ..refusals import Refusal
from ..saving.ask_first import AskFirst


logger = logging.getLogger(__name__)

BUSY = "The site is very busy. Please try again in a moment."


async def _answer(_request: Request, exc: Refusal) -> JSONResponse:
    content = {"detail": exc.detail}
    if isinstance(exc, AskFirst):
        content["question"] = exc.question
    return JSONResponse(status_code=exc.status_code, content=content, headers=exc.headers)


def answer_busy() -> JSONResponse:
    """Every database connection was in use for too long, or the database does not answer."""
    return JSONResponse(status_code=503, content={"detail": BUSY}, headers={"Retry-After": "10"})


async def _no_connection(_request: Request, exc: PoolTimeout) -> JSONResponse:
    logger.error("No database connection was free: %s", exc)
    return answer_busy()


def answer_refusals(app: FastAPI) -> None:
    app.exception_handler(Refusal)(_answer)
    app.exception_handler(PoolTimeout)(_no_connection)
