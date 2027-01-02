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

"""What people type is checked by one rule for each kind of input, so that every screen gives the same answer."""

import ast
import re

import security_guard

from app.values.bounded_types import EMAIL_LENGTH, PHONE_LENGTH
from app.values.field_errors import CONTACT_NEEDED
from tests.support.paths import REPO

APP = REPO / "api" / "app"
WEB = REPO / "web" / "src"


def _python():
    return {str(p.relative_to(APP)): p.read_text(encoding="utf-8") for p in sorted(APP.rglob("*.py"))}


def _sources():
    return [security_guard.Source(name, text, ast.parse(text)) for name, text in _python().items()]


def _typed_fields():
    """(file, field, type) of what a request may carry: the fields of each model, and form fields sent with a file."""
    for source in _sources():
        for field, _, stmt in security_guard.model_fields(source):
            yield source.rel, field, ast.unparse(stmt.annotation).removesuffix(" | None"), stmt
        for function in security_guard.functions(source.tree):
            for arg, default in security_guard.parameters(function):
                if arg.annotation and isinstance(default, ast.Call) and ast.unparse(default.func) == "Form":
                    yield source.rel, f"{function.name}.{arg.arg}", ast.unparse(arg.annotation).removesuffix(" | None"), arg


# Where a password is hashed. The first two are for passwords people choose; the others make random ones.
_CHOSEN = {"sign_in/registration.py", "sign_in/password_routes.py"}
_RANDOM = {"auth/schema.py", "sign_in/session_routes.py", "sign_in/sso.py", "accounts/users.py"}


def test_a_password_somebody_chooses_passes_the_one_rule():
    hashes = {name for name, text in _python().items() if "hash_password(" in text and name != "auth/passwords.py"}
    assert hashes == _CHOSEN | _RANDOM, "Check a chosen password with validate_password_strength, then list the file here."
    assert {name for name in hashes if "validate_password_strength(" in _python()[name]} == _CHOSEN


def test_nothing_else_measures_a_password():
    """The password of a backup archive encrypts a file, so it has a rule of its own."""
    measures = re.compile(r"len\([\w.]*password\w*(?:\.strip\(\))?\)")
    assert {name for name, text in _python().items() if measures.search(text)} == {"auth/passwords.py", "backup/offsite.py"}


_OTHER_CONTACT_FIELDS = {
    # Lists of addresses, read by integrations/email_lists.py or email_addresses.parse_and_validate_forward_emails.
    "EmailTestIn.to_email", "NotificationRuleIn.extra_emails", "FormIn.forward_emails", "FormPatch.forward_emails", "SlaRulePatch.escalation_email",
    # The form sends back a number saved before there was a rule, so edits.py checks it only when it was changed.
    "PermitDraftPatchIn.applicant_phone", "PermitPatchIn.applicant_phone",
}


def test_a_field_for_a_phone_number_or_an_address_has_the_type_that_checks_it():
    """A field with another name, such as "contact", is not noticed here."""
    wrong = {
        field for _, field, kind, _ in _typed_fields()
        if kind != "bool" and (
            ("phone" in field.split(".")[1] and kind not in ("Phone", "ListedPhone"))
            or ("email" in field.split(".")[1] and kind != "Email")
        )
    }
    assert wrong == _OTHER_CONTACT_FIELDS, "Use Email, Phone or ListedPhone from bounded_types.py."


def test_an_address_put_into_a_page_is_escaped_with_its_quotes():
    """An address may have an apostrophe, which would end an attribute in single quotes."""
    assert [name for name, text in _python().items() if "quote=False" in text] == []


# Text a request must carry that has a check of its own, which also says what is wrong with an empty one.
_CHECKED_ELSEWHERE = {
    # Dates, amounts, web addresses and codes, each read by its own function.
    "CalendarEventIn.event_date", "ProgramIn.start_date", "PublicReservationIn.event_date", "PeriodIn.sales_open_at", "PeriodIn.starts_at",
    "PeriodIn.ends_at", "OfferIn.until", "NoticeOfViolationIn.violation_datetime", "NoticeOfViolationIn.compliance_deadline",
    "RecordPaymentIn.payment_amount", "RefundIn.refund_amount", "ImportUrlItem.url", "WebhookIn.target_url", "FieldDef.key",
    "TenantCreateIn.slug", "TotpVerifyIn.code", "VerifySessionIn.session_id",
    # One of a list of known words.
    "BulkSectionActionIn.action", "PermitEvaluateIn.check_type", "ResolveOneIn.item_key", "AuditRemediateIn.source_type",
    "RemediationRequestUpdateIn.status", "TriageUpdateIn.triage_status", "PresetApplyIn.preset", "AiPendingActionIn.tool",
    # Passwords and links are never trimmed, and signing in does not say what was wrong.
    "ChangePasswordIn.current_password", "ChangePasswordIn.new_password", "PasswordResetConfirmIn.new_password", "RegisterIn.password",
    "LoginIn.username", "LoginIn.password", "ReauthIn.password", "TotpVerifyIn.password", "PasswordResetRequestIn.identifier",
    "PasswordResetCheckIn.token", "PasswordResetConfirmIn.token", "EmailVerificationConfirmIn.token", "AiPendingActionIn.confirm_token",
    # What a person asks the assistant, and what it answered.
    "AiCommandIn.prompt", "AiHistoryMsg.text",
    "CheckoutIn.item_type",
    # An empty row in the settings list is left out.
    "AgendaCategoryIn.name",
    # An empty note is deleted.
    "NoteIn.note",
    # A whole page.
    "CompanionUpsertIn.html_content",
}


def _is_required(stmt):
    if not isinstance(stmt, ast.AnnAssign):
        return False
    default = stmt.value
    if isinstance(default, ast.Call):
        default = default.args[0] if default.args else next((k.value for k in default.keywords if k.arg == "default"), None)
        return default is None or ast.unparse(default) == "..."
    return default is None


def test_text_that_must_be_there_cannot_be_only_spaces():
    plain = {field for _, field, kind, stmt in _typed_fields() if kind == "str" and _is_required(stmt)}
    assert plain == _CHECKED_ELSEWHERE, "Use RequiredText from bounded_types.py."


def test_a_change_cannot_blank_what_a_new_record_must_have():
    """ThingPatch.name follows ThingIn.name."""
    kinds = {field: kind for _, field, kind, _ in _typed_fields()}
    needed = {re.sub(r"In\.", ".", field) for field, kind in kinds.items() if kind == "RequiredText"}
    blanked = {
        field for field, kind in kinds.items()
        if kind == "str" and (twin := re.sub(r"Patch(In)?\.", ".", field)) != field and twin in needed
    }
    # The body is one of a list of known words.
    assert blanked == {"AgendaPatch.body"}, "Use RequiredText | None from bounded_types.py."


def test_a_way_to_reply_is_asked_for_in_one_place():
    """An email address or a phone number, by require_contact in field_errors.py. An address alone may still be asked for."""
    own = re.compile(r"""raise field_error\([^)]*["']\w*email["'],\s*["']\w*phone["']""")
    assert {name for name, text in _python().items() if own.search(text)} == set()


def test_the_browser_stops_at_the_lengths_of_the_server():
    limits = (WEB / "core" / "contactLimits.ts").read_text(encoding="utf-8")
    assert f"EMAIL_LENGTH = {EMAIL_LENGTH};" in limits and f"PHONE_LENGTH = {PHONE_LENGTH};" in limits
    assert f"CONTACT_NEEDED = '{CONTACT_NEEDED}';" in limits
    for page in WEB.rglob("*.tsx"):
        text = page.read_text(encoding="utf-8")
        for tag in re.findall(r"<input\b.*?/>", text, re.S):
            for kind, length in (("email", "EMAIL_LENGTH"), ("tel", "PHONE_LENGTH")):
                assert f'type="{kind}"' not in tag or f"maxLength={{{length}}}" in tag, f"{page.name}: {tag}"
        assert not re.search(r"(?:Enter|Give) an email(?: address)? or a phone", text), f"{page.name}: use ContactHint."


def test_the_message_about_an_empty_field_is_written_once():
    """The type answers it. Where the need depends on something else, use REQUIRED from field_errors.py."""
    own = re.compile(r"""field_error\(\s*f?["'][^"']*(?:is required|are required|cannot be empty)["']""")
    assert {name for name, text in _python().items() if own.search(text)} == set()


# Written only by the software, or put in one case before it is saved, so an exact comparison is enough.
_EXACT = {
    "slug", "schema_name", "token", "token_hash", "session_id", "stripe_id", "complaint_number", "work_order_number", "request_number",
    "reservation_number", "registration_number", "permit_number", "order_number", "reference_number", "topic", "source_type",
    "source_permit_id", "target_permit_id", "link_type", "period_id", "map_id", "permit_type_id", "chapter_id", "source_id",
}


def test_a_name_that_must_be_unique_is_so_whatever_its_capitals():
    text = "\n".join(_python().values())
    alone = re.findall(r"^\s+(\w+)\s+TEXT (?:NOT NULL )?UNIQUE", text, re.M)
    together = [name.strip() for names in re.findall(r"^\s+UNIQUE \(([\w, ]+)\)", text, re.M) for name in names.split(",")]
    any_case = set(re.findall(r"UNIQUE INDEX[^;]*?\([^;]*?(?:LOWER|UPPER)\((\w+)\)\)", text)) | set(re.findall(r'Name\("\w+", "(\w+)"', text))
    assert set(alone + together) - any_case == _EXACT & set(alone + together), "Make the index with unique_names.OneOfEach."


def test_typed_dates_and_times_are_read_in_one_place():
    reads = re.compile(r"\b(?:fromisoformat|strptime)\(")
    assert {name for name, text in _python().items() if reads.search(text)} == {
        "values/dates.py",
        # The time by the clock of the city, which has no zone, as the notice shows it.
        "modules/complaints/violation_notices.py",
        # Dates found in the text of an ordinance.
        "modules/codification/parser/ocr_and_clean.py",
        # What the software saved, or checked a moment before.
        "backup/offsite.py", "backup/restore.py", "values/civic_time.py", "payments/bill_pdfs.py",
        "modules/agendas/backlog_due.py", "modules/communications/pages/accessibility_results.py",
        "modules/permits/compliance/certificate.py",
        "modules/permits/review/public_hearing.py", "modules/permits/reports/common.py",
        "modules/spots/periods.py",
    }, "Use the readers in dates.py."


def test_an_end_is_compared_with_its_start_in_one_place():
    own = re.compile(r"""raise field_error\(\s*f?["'][^"']*\bbefore (?:it|the)\b[^"']*(?:start|publish|effective|last one)""")
    assert {name for name, text in _python().items() if own.search(text)} == {
        "modules/calendar/editing.py",  # times of the day, and an evening may end after midnight
    }, "Use require_order in dates.py."


def test_a_search_pattern_is_made_in_one_place():
    # `%{` in a string made with f, and `ILIKE %s` with several columns, are how each search made its own rule.
    own = re.compile(r"""f["']%\{[^"']*%["']|["']%["'] \+|ILIKE %\(?\w*\)?s OR (?!REPLACE)[\w.:]+ ILIKE|(?:strpos|position)\([^"]*\blower\(""")
    assert {name for name, text in _python().items() if own.search(text)} == {
        # The words of a question to the assistant, of which a phrase is one.
        "modules/agendas/text_search.py",
        # The staff title that names a department.
        "modules/permits/notifications.py",
    }, "Search with concat_ws(...) ILIKE ALL(%s) and each_word from search_words.py."


def test_the_browser_searches_by_the_same_rule():
    """Each word, in any order. `includes` of what was typed only finds the words as they were typed together."""
    phrase = re.compile(r"toLowerCase\(\)\.includes\((?:q|ql|term|query|search|\w+\.trim\(\)\.toLowerCase\(\))\)")
    own = {str(p.relative_to(WEB)) for p in WEB.rglob("*.ts*") if "__tests__" not in p.parts and phrase.search(p.read_text(encoding="utf-8"))}
    assert not own, "Use hasEveryWord from core/searchWords.ts."


def test_every_search_box_stops_at_the_length_the_server_takes():
    from app.answers.paging import SEARCH_LENGTH

    # Looking up one bill needs its number, so it has a least length too.
    own = {name for name, text in _python().items() if re.search(r"\b(?:q|search)\b[^\n]*Query\([^\n]*max_length", text)}
    assert own == {"payments/bills.py"}, "Use Search from paging.py."
    assert f"SEARCH_LENGTH = {SEARCH_LENGTH};" in (WEB / "core" / "searchWords.ts").read_text(encoding="utf-8")
    box = re.compile(r"""<input\b(?:(?!/>)[\s\S])*?(?:type="search"|(?:placeholder|aria-label)="Search)(?:(?!/>)[\s\S])*/>""")
    open_ended = {
        str(p.relative_to(WEB)) for p in WEB.rglob("*.tsx") if "__tests__" not in p.parts
        for tag in box.findall(p.read_text(encoding="utf-8")) if "maxLength={SEARCH_LENGTH}" not in tag and 'type="checkbox"' not in tag
    }
    assert not open_ended, "Give the search box maxLength={SEARCH_LENGTH}."


def test_saving_a_form_never_stops_without_a_word():
    """The server says "This is required" beside an empty field. A handler that returns first says nothing to anybody."""
    silent = re.compile(r"if \([^\n]*!\w+(?:[.?]+\w+)*\.trim\(\)[^\n]*\) return;")
    searches = {"modules/codification/reader/useCodeSearch.ts"}  # an empty search announces no results
    assert {str(p.relative_to(WEB)) for p in WEB.rglob("*.ts*") if "__tests__" not in p.parts
            and silent.search(p.read_text(encoding="utf-8"))} == searches, "Send it, or show missingError(field)."


def test_a_username_is_checked_in_one_place():
    own = re.compile(r"\{2,64\}")
    assert {name for name, text in _python().items() if own.search(text) and "username" in text.lower()} == {"auth/usernames.py"}


def test_a_name_that_stands_for_nobody_comes_from_the_list_no_account_may_use():
    """Records name who did something. An account called "system" would seem to have done what the app did."""
    who = {"actor", "actor_username", "created_by", "updated_by", "uploaded_by", "recorded_by", "username"}
    sources = _sources()
    takes = {n.name: [a.arg for a in n.args.args] for s in sources for n in ast.walk(s.tree) if isinstance(n, ast.FunctionDef)}

    def given(node):
        if isinstance(node, ast.Call):
            return [*zip(takes.get(getattr(node.func, "id", getattr(node.func, "attr", "")), []), node.args, strict=False), *((k.arg, k.value) for k in node.keywords)]
        if isinstance(node, ast.Dict):
            return [(getattr(k, "value", None), v) for k, v in zip(node.keys, node.values, strict=True)]
        if isinstance(node, ast.FunctionDef):
            return [(a.arg, v) for a, v in zip(reversed(node.args.args), reversed(node.args.defaults), strict=False)]
        return [(getattr(t, "id", ""), node.value) for t in node.targets] if isinstance(node, ast.Assign) else []

    def typed(value):
        parts = [value.body, value.orelse] if isinstance(value, ast.IfExp) else value.values if isinstance(value, ast.BoolOp) else [value]
        return any(isinstance(v, ast.Constant) and isinstance(v.value, str) and v.value for v in parts)

    found = {f"{s.rel}:{n.lineno}" for s in sources for n in ast.walk(s.tree) for name, value in given(n) if name in who and typed(value)}
    assert not found, "Take it from app/text/stand_ins.py"


def test_an_uploader_is_compared_with_an_account_in_one_place():
    compared = re.compile(r"""\["uploaded_by"\][^\n]{0,8}(==|!=)|uploaded_by (=|<>) %s""")
    assert {name for name, text in _python().items() if compared.search(text)} == {"modules/complaints/queries.py"}, "Use same_person."


def test_a_web_address_is_checked_in_one_place():
    address = re.compile(r"""%5c|scheme(?:\.lower\(\))? not in \(["']http""", re.I)
    assert {name for name, text in _python().items() if address.search(text)} == {
        "values/web_addresses.py",
        # Where to send someone after signing in: a page of this site only.
        "sign_in/sso.py",
        # Addresses that the server itself reads, which must not be inside the city's own network.
        "other_sites/external_search.py", "modules/codification/url_discovery.py",
    }, "Use web_address."
