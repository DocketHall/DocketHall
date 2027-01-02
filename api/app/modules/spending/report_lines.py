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

"""The lines of a report of CTAS. It is a PDF whose columns are only places on the page."""
from __future__ import annotations

import re

from ...processes.separate_process import WORKER, PdfJobError, run_job
from ...refusals import Refusal
from ...values.money import read_signed_cents

_MONEY = re.compile(r"-?\$?\(?-?\$?[\d,]+\.\d\d\)?")
DAY = re.compile(r"\d{1,2}/\d{1,2}/\d{4}")
# Words this close in height are on one line.
_SAME_LINE = 3.0
_MOST_WORDS = 200_000


def pages_with(words: str, pdf: bytes) -> list[list[list]]:
    """The pages of an uploaded file that have these words, each as its words and their places."""
    try:
        return run_job(WORKER, "placed_words", pdf, only=words, max_words=_MOST_WORDS)[0]
    except PdfJobError as exc:
        raise Refusal(str(exc), status_code=exc.status_code) from exc
    except ValueError as exc:  # a rule of the reader, such as a password
        raise Refusal(str(exc)) from exc


def cents_in(text: str) -> int | None:
    """Below zero is written -$5.00 or ($5.00)."""
    if not _MONEY.fullmatch(text):
        return None
    amount = text.strip("-$()")
    return read_signed_cents(amount if len(amount) + text.startswith("$") == len(text) else f"-{amount}")


def lines_of(words: list[list]) -> list[list[list]]:
    """The words of a page by line, each from left to right."""
    lines: list[list[list]] = []
    for word in sorted(words, key=lambda w: (w[1], w[0])):
        if lines and word[1] - lines[-1][0][1] <= _SAME_LINE:
            lines[-1].append(word)
        else:
            lines.append([word])
    return [sorted(line) for line in lines]


def text_of(words: list[list]) -> str:
    return " ".join(word[3] for word in words)


def cells_of(line: list[list], columns: list[float]) -> list[str]:
    cells: list[list[list]] = [[] for _ in range(len(columns) + 1)]
    for word in line:
        cells[sum(1 for start in columns if word[0] >= start)].append(word)
    return [text_of(cell) for cell in cells]


def charged_in(cell: str) -> dict | None:
    """The account and its share, which the last two columns give together."""
    code, _, amount = cell.rpartition(" ")
    cents = cents_in(amount)
    return {"code": code, "cents": cents} if code and cents is not None else None
