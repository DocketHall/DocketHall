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

"""Whoever can lose a long text, an amount or a date to somebody else is asked: the server compares, and every form says what it had opened."""

import re
import typing

from annotated_types import MaxLen
from fastapi.routing import iter_route_contexts
from tests.support.call_graph import APP, name_of, reaches
from tests.support.two_editors import EDITORS, LINES, OWN_FORMS, saved_by, sent_models
from tests.support.web_source import WEB_SRC, source_files

_LONG = 1000  # characters: a text that takes work to write
_ADDRESS = re.compile("url|endpoint")
_AMOUNT_OR_DATE = re.compile("amount|fee|price|cost|deposit|_cents$|_date$|_at$|_time$")
_CALL = re.compile(r"\b(?:api|publicRequest|jsonReq)(?:<[^(]*>)?\(")

# Saves with a body that is built elsewhere, and nothing in it is a text that somebody could lose.
_NO_TEXT = {
    "admin/backup/RetentionTab.tsx": "numbers",
    "admin/backup/useOffsiteForm.ts": "connection settings",
    "admin/integrations/EmailTab.tsx": "connection settings",
    "admin/integrations/GeminiTab.tsx": "connection settings",
    "admin/integrations/GoogleTab.tsx": "connection settings",
    "admin/integrations/O365Tab.tsx": "connection settings",
    "admin/integrations/StripePaymentsCard.tsx": "connection settings",
    "admin/integrations/PrintMailCard.tsx": "connection settings",
    "admin/pdfAccessibility/triage.ts": "a status, with a reason that is typed anew each time",
    "admin/residents/RulesTab.tsx": "numbers and switches",
    "admin/users/GrantsDialog.tsx": "permissions",
    "core/ModuleNotificationsCard.tsx": "who is emailed about what",
    "core/myAccount/AddressForm.tsx": "a person's own address",
    "core/myAccount/ProfileCard.tsx": "a person's own name and address",
    "modules/agendas/live/useBroadcast.ts": "what the hall screen shows now",
    "modules/calendar/programs/useProgramRoster.ts": "one status menu",
    "modules/calendar/useReservationActions.ts": "one status",
    "modules/permits/PermitNextStep.tsx": "one status",
    "modules/permits/tabs/MarkPaidForm.tsx": "a payment that is new each time",
    "modules/permits/RequestChangesForm.tsx": "a new message, which always takes the place of the last one",
    "modules/permits/reports/InspectorFeeReport.tsx": "a rate and the names of columns",
    "modules/permits/workspace/WatchersPanel.tsx": "who watches the permit",
    "modules/spots/SpotMapsPanel.tsx": "menus, and places on a map",
}


def _length(annotation, metadata=()) -> int:
    """How long this text may be. 0 for what is not text."""
    limits = [part.max_length for part in metadata if isinstance(part, MaxLen)]
    if annotation is str:
        return limits[0] if limits else 0
    inside = [_length(part, (*metadata, *getattr(part, "__metadata__", ()))) for part in typing.get_args(annotation) if part is not type(None)]
    return max(inside, default=0) if typing.get_origin(annotation) not in (list, dict) else 0


def _saving_routes() -> dict[str, dict]:
    """The fields that each route which changes a record can be sent."""
    from app.main import app

    return {
        name_of(route.endpoint): {name: field for model in sent_models(route.endpoint) for name, field in model.model_fields.items()}
        for route in iter_route_contexts(app.routes) if (getattr(route, "methods", None) or set()) & {"PATCH", "PUT"}
    }


def _long_texts() -> dict[str, set[str]]:
    """For every route that changes a record, the long texts that its body can hold."""
    found = {
        route: {name for name, field in fields.items() if _length(field.annotation, tuple(field.metadata)) >= _LONG and not _ADDRESS.search(name)}
        for route, fields in _saving_routes().items()
    }
    return {name: texts for name, texts in found.items() if texts}


def _saves() -> list[tuple[str, str]]:
    """Every request of the web app that changes a record: the file, and the call as it is written."""
    found = []
    for path in source_files():
        text = path.read_text(encoding="utf-8")
        for start in _CALL.finditer(text):
            depth = 0
            for at in range(start.end() - 1, len(text)):
                depth += (text[at] == "(") - (text[at] == ")")
                if not depth:
                    break
            call = text[start.start():at + 1]
            if "__tests__" not in path.parts and re.search(r"method: [^,]*'(PATCH|PUT)'", call):
                found.append((path.relative_to(WEB_SRC).as_posix(), call))
    return found


def _names_sent(call: str) -> set[str] | None:
    """The names in a body that is written out in the call, or None for a body that is made elsewhere."""
    if "body" not in call:
        return set()
    body = re.search(r"body: (?:JSON\.stringify\()?\{(.*)", call, re.DOTALL)
    if not body or "..." in body[1]:
        return None
    return set(re.findall(r"(\w+)(?=:| *[,}])", body[1]))


def test_the_server_compares_every_long_text_before_it_is_replaced():
    routes = _long_texts()
    assert len(routes) > 40  # the search finds them
    unasked = {route: texts for route, texts in routes.items() if not reaches(route, "saving/two_editors.py:ask_before_overwriting") and not reaches(route, "saving/two_editors.py:ask_about")}
    assert unasked == {}, "save with update_row(), or call ask_before_overwriting() first"


def test_the_server_compares_every_amount_and_date_before_it_is_replaced():
    unasked = {
        route for route, fields in _saving_routes().items() if any(map(_AMOUNT_OR_DATE.search, fields))
        and not reaches(route, "saving/two_editors.py:ask_before_overwriting") and not reaches(route, "saving/two_editors.py:ask_about")
    }
    assert unasked == {
        "modules/permits/reports/doli.py:update_doli_report_config",  # shares and columns of a report
        "pdf_accessibility/review_routes.py:upsert_pdf_triage",  # the date and the reason are given anew with each decision
    }, "save with update_row(), or call ask_before_overwriting() first"


def test_every_editor_is_tried_with_two_people_and_with_awkward_values():
    tried = {name_of(saved_by(editor)) for editor in [*EDITORS.values(), *OWN_FORMS.values()]}
    # The settings of a sign-in service are stored as one value, which no form marks.
    assert _long_texts().keys() - tried == {"sign_in/sso.py:update_o365_config"}, "add it to EDITORS in tests/support/two_editors.py"


# Boxes that are ticked, or what the converter found: nobody writes these lines.
_NOT_WRITTEN = {("season", "map_ids"), ("web version of a file", "review_notes")}


def _is_list(annotation) -> bool:
    return typing.get_origin(annotation) is list or any(map(_is_list, typing.get_args(annotation)))


def test_every_list_is_compared_line_by_line_or_named_as_one():
    from app.saving.two_editors import TOGETHER

    lists = {
        (kind, name) for kind, editor in EDITORS.items() for model in sent_models(saved_by(editor))
        for name, field in model.model_fields.items() if _is_list(field.annotation) and typing.get_origin(field.annotation) is not dict
    }
    assert {name for _, name in lists} >= TOGETHER, "take out what is no longer a list"
    assert {(kind, name) for kind, name in lists if name not in TOGETHER} - _NOT_WRITTEN == LINES.keys(), "add three lines of it to LINES in tests/support/two_editors.py"


def test_a_form_marks_the_record_that_the_server_sent():
    made_over = re.compile(r"\bopened\b\s*[=:]\s*\w*[pP]ayload\(|\bsetOpened\([^\n]*[pP]ayload\(")
    wrong = [path.relative_to(WEB_SRC).as_posix() for path in source_files() if "__tests__" not in path.parts and made_over.search(path.read_text(encoding="utf-8"))]
    assert wrong == [], "pass the record as it was loaded, not what the form makes of it: the server compares with the first"


def test_what_was_opened_is_not_read_when_the_form_is_saved():
    """By then the list can have been loaded again, with the text of somebody else in it."""
    read_now = re.compile(r"\bopened: \{[^}]*?\b(\w+): (?!opened\b|saved\b)\w+!?\.\1\b")
    assert [file for file, call in _saves() if read_now.search(call)] == [], "pass what the field held when the person began: `was` of RowTextBox, InlineEditable or useRowDraft"


def test_every_form_says_what_it_had_opened():
    long_texts, saves = set().union(*_long_texts().values()), _saves()
    assert len(saves) > 100
    silent = [(file, _names_sent(call)) for file, call in saves if not re.search(r"\bopened\b", call)]
    wrong = {file: names for file, names in silent if file not in _NO_TEXT and (names is None or names & long_texts or any(map(_AMOUNT_OR_DATE.search, names)))}
    assert wrong == {}, "pass `opened` to api(): the record as the form was opened with it"
    assert _NO_TEXT.keys() <= {file for file, _ in silent}, "take out what is no longer needed"


def test_nobody_compares_in_a_way_of_their_own():
    own = re.compile(r"expected_updated_at|\bbased_on\b|x-opened", re.IGNORECASE)
    files = [*APP.rglob("*.py"), *(path for path in source_files() if "__tests__" not in path.parts)]
    assert {path.name for path in files if own.search(path.read_text(encoding="utf-8"))} == {"two_editors.py", "openedText.ts"}
