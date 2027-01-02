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

"""Two people have the same record open. The second to save is told, and nothing is replaced without a yes."""

import contextlib
import json
from urllib.parse import quote

import psycopg
import pytest
from tests.support.one_of_each import one_of_each
from tests.support.payments import make_permit, ok, sql
from tests.support.permits import sign_up
from tests.support.questions import agree, question, yes
from tests.support.two_editors import AWKWARD, EDITORS, HELD, LINES, LISTS, MINE, OWN_FORMS, SAID, THEIRS, opened, said, saved_by, sent_as, sent_models

TITLE = "This was changed after you opened it. Replace the other text with yours?"
# The log keeps no entry of its own for these, or keeps it under the meeting or by another name.
# A part of a permit is logged under the permit, so the last entry can be about another part.
_NOT_NAMED = {"review step", "inspection", "fee", "agenda item", "further motion", "agenda paper", "backlog item", "agenda preferences", "meeting and minutes", "council proposal", "document template"}


@pytest.fixture
def lee(api_app):
    return sign_up(api_app, "admin")


class Form:
    """An editor and one record, as the screens use them."""

    def __init__(self, editor, made):
        names = {name.replace(".", "_"): value for name, value in made.items()}
        self.editor, self.id = editor, made.get(editor.table if editor.key == "id" else f"{editor.table}.{editor.key}")
        fill = {**names, "id": self.id}
        self.read_url = editor.read.replace(".", "_").format(**fill)
        self.also = {name: [made[table] for table in value] if isinstance(value, list) else value for name, value in editor.also.items()}
        self.save_url = editor.save.replace(".", "_").format(**fill)

    def open(self, person, name) -> dict:
        return said(ok(person.get(self.read_url)), self.id, name, self.editor.key)

    def request(self, name, text, record=None) -> dict:
        sent = {**self.also, sent_as(name): text}
        if record and self.editor.method == "PUT":  # these forms send all they hold, and say what each of those texts was
            record = {field: value for field, value in record.items() if field in sent}
        return {"json": sent, "headers": opened(record) if record else {}}

    def save(self, person, name, text, record=None):
        return person.request(self.editor.method, self.save_url, **self.request(name, text, record))

    def agree(self, person, name, text, record=None):
        return agree(person, self.editor.method, self.save_url, **self.request(name, text, record))


@pytest.fixture
def made(request, admin_client, applicant_client):
    # Records of different kinds have different numbers, so that one is not taken for the other.
    sql("SELECT count(setval(quote_ident(schemaname) || '.' || quote_ident(sequencename), coalesce(last_value, 0) + 1000 * place, false)) "
        "FROM (SELECT *, row_number() OVER () AS place FROM pg_sequences WHERE schemaname = current_schema()) AS numbers")
    users = [dict(zip(("id", "username", "email"), row, strict=True))
             for row in [sql("SELECT id, username, email FROM users WHERE id = %s", ok(c.get("/api/me"))["id"]) for c in (applicant_client, admin_client)]]
    return one_of_each(*users) | {"core_sla_rules.rule_key": sql("SELECT rule_key FROM core_sla_rules ORDER BY rule_key LIMIT 1")[0]}


@pytest.mark.parametrize("kind", EDITORS)
def test_the_second_to_save_is_asked_and_sees_the_other_text(kind, admin_client, lee, made):
    form = Form(EDITORS[kind], made)
    for name in form.editor.fields:
        theirs, mine = LISTS.get(name, (f"<p>{THEIRS}</p>", f"<p>{MINE}</p>") if name in ("body", "html_content") else (THEIRS, MINE))
        before = form.open(admin_client, name)
        ok(form.agree(lee, name, theirs, form.open(lee, name)))
        saved = form.open(lee, name)[name]

        asked = question(form.save(admin_client, name, mine, before))
        assert asked["title"] == TITLE, (name, asked)
        assert isinstance(theirs, list) or (SAID.get(theirs, str(theirs)) if name in LISTS else THEIRS) in " ".join(asked["because"]), (name, asked)
        assert (lee.user["username"] in asked["because"][0]) is (kind not in _NOT_NAMED), (name, asked)
        assert form.open(admin_client, name)[name] == saved, name

        ok(form.agree(admin_client, name, mine, before))
        assert form.open(lee, name)[name] != saved, name


@pytest.mark.parametrize("kind", EDITORS)
def test_nobody_is_asked_who_replaces_nothing_unseen(kind, admin_client, lee, made):
    form = Form(EDITORS[kind], made)
    asked = []
    for name in form.editor.fields:
        theirs, mine = LISTS.get(name, (THEIRS, MINE))
        before = form.open(admin_client, name)
        for who, text, opened_with in (
            (lee, theirs, "now"),
            (admin_client, theirs, "before"),  # the same text
            (admin_client, mine, "own save"),  # one person, twice in a row
            (lee, theirs, "now"),
            (lee, mine, "nothing"),  # as a script does
        ):
            record = {"now": form.open(who, name), "before": before, "own save": {name: HELD.get(theirs, theirs) if name.endswith("_cents") else theirs}, "nothing": None}[opened_with]
            res = form.save(who, name, text, record)
            if res.status_code == 409:
                asked.append((name, text, res.json().get("question", res.text)))
                ok(form.agree(who, name, text, record))
            else:
                ok(res)
    assert [q for q in asked if q[2]["title"] == TITLE] == []


def _columns_of_the_form(editor) -> dict[str, tuple[str, bool]]:
    """The columns of the record that the request may change: type, and whether there may be nothing."""
    from app.db import pool

    sent = {name for model in sent_models(saved_by(editor)) for name in model.model_fields}
    with pool.connection() as conn:
        rows = conn.execute("SELECT column_name, data_type, is_nullable FROM information_schema.columns "
                            "WHERE table_schema = current_schema() AND table_name = %s", (editor.table,)).fetchall()
    return {row[0]: (row[1], row[2] == "YES") for row in rows if row[0] in sent}


# Written in another way than the browser writes it.
_AWKWARD_TYPES = {
    "integer": "7", "bigint": "1250", "numeric": "12.50", "double precision": "44.0", "date": "2039-02-03",
    "timestamp with time zone": "2039-02-03 23:05:06.789-06",
}


def _store(editor, record_id, filled: str) -> None:
    """Give every such column nothing, or an awkward value. What the database refuses stays as it is."""
    for name, (kind, nullable) in _columns_of_the_form(editor).items():
        if name in editor.also or name == editor.key or name.endswith("_id") or name in ("position", "sort_order"):
            continue  # without these it cannot be saved
        if filled == "nothing":
            values = [None] if nullable else [""] if kind == "text" else [json.dumps(type(AWKWARD[name])())] if kind == "jsonb" else []
        elif kind == "jsonb":
            values = [json.dumps(AWKWARD[name])]  # a new list needs an entry there
        elif kind in _AWKWARD_TYPES:
            values = [_AWKWARD_TYPES[kind]]
        else:
            values = [" Año & “Søn”\r\n\r\nTwo  lines "] if name in editor.fields and name not in LISTS else []
        for value in values:
            with contextlib.suppress(psycopg.errors.IntegrityError):
                where = f"{editor.key} = %s" if record_id is not None else "%s::int IS NULL"
                sql(f"UPDATE {editor.table} SET {name} = %s WHERE {where}", value, record_id)


@pytest.mark.parametrize("filled", ["nothing", "awkward values"])
@pytest.mark.parametrize("kind", [*EDITORS, *OWN_FORMS])
def test_what_the_form_was_opened_with_is_what_the_server_compares(kind, filled, admin_client, made, monkeypatch):
    from app.saving import two_editors

    form = Form((EDITORS | OWN_FORMS)[kind], made)
    sql("UPDATE contractor_licenses SET user_id = %s WHERE id = %s", ok(admin_client.get("/api/me"))["id"], made["contractor_licenses"])
    name = form.editor.fields[0]
    ok(form.agree(admin_client, name, LISTS.get(name, (THEIRS, 0))[0]))  # settings have no row before the first save
    _store(form.editor, form.id, filled)
    record = form.open(admin_client, name)

    compared = []
    changed_since_opened = two_editors.changed_since_opened
    monkeypatch.setattr(two_editors, "changed_since_opened", lambda stored: compared.append(changed_since_opened(stored)) or changed_since_opened(stored))
    columns = _columns_of_the_form(form.editor).keys()
    whole = {field: value for field, value in record.items() if field in columns} if form.editor.method == "PUT" else {}
    res = admin_client.request(form.editor.method, form.save_url, headers=opened(record), json={**form.also, **whole, name: LISTS.get(name, (0, MINE))[1]})
    assert compared, (res.status_code, res.text)
    assert [field for fields in compared for field in fields if field.partition(".")[0] in columns] == []
    ok(res)


def test_votes_are_saved_as_one_because_the_tally_counts_them_and_the_question_names_the_member(admin_client, lee, made):
    form = Form(EDITORS["agenda item"], made)
    votes = [{"member": member, "vote": "aye"} for member in ("Lee", "Patel", "Kim", "Diaz")]
    ok(form.agree(admin_client, "minutes_roll_call", votes))
    before = form.open(admin_client, "minutes_roll_call")
    ok(form.agree(lee, "minutes_roll_call", [votes[0], {"member": "Patel", "vote": "nay"}, *votes[2:]]))
    asked = question(form.save(admin_client, "minutes_roll_call", [{"member": "Lee", "vote": "absent"}, *votes[1:]], before))
    assert asked["because"][0] == "Patel now says: “nay”" and len(asked["because"]) == 2
    ok(form.agree(lee, "minutes_roll_call", votes[:1]))
    asked = question(form.save(admin_client, "minutes_roll_call", [], before))
    assert asked["because"][0] == "Minutes roll call was changed."


@pytest.mark.parametrize(("kind", "name"), LINES)
def test_two_people_who_change_different_lines_of_a_list_are_not_asked_and_lose_nothing(kind, name, admin_client, lee, made):
    form, (first, second, third) = Form(EDITORS[kind], made), LINES[kind, name]
    ok(form.agree(admin_client, name, [first, second, third]))
    before = form.open(admin_client, name)
    assert len(before[name]) == 3
    ok(form.agree(lee, name, before[name][1:], form.open(lee, name)))
    res = form.save(admin_client, name, [before[name][0], before[name][2]], before)
    assert res.status_code != 409 or res.json()["question"]["title"] != TITLE, res.text
    ok(form.agree(admin_client, name, [before[name][0], before[name][2]], before))
    assert form.open(admin_client, name)[name] == before[name][2:]


def test_a_change_to_another_field_or_by_a_job_is_no_change_to_this_one(admin_client, lee, made):
    form = Form(EDITORS["page"], made)
    before = form.open(admin_client, "body")
    ok(form.save(lee, "summary", THEIRS, before))
    sql("UPDATE city_pages SET updated_at = now() + interval '1 hour' WHERE id = %s", form.id)
    ok(form.save(admin_client, "body", MINE, before))
    after = form.open(lee, "body")
    assert after["summary"] == THEIRS and after["body"] == MINE


def test_the_same_amount_or_moment_typed_in_another_way_is_no_change(admin_client, lee, made):
    for kind, name, theirs, mine in (("bill", "amount_due", "$1,075.00", "1075"), ("agenda paper", "title", "$5 a page", "$5 a page")):
        form = Form(EDITORS[kind], made)
        before = form.open(admin_client, name)
        ok(form.agree(lee, name, theirs))
        ok(form.save(admin_client, name, mine, before))
        assert form.open(admin_client, name)[name] == theirs


def test_one_save_of_two_records_can_be_agreed_to(admin_client, lee, made):
    form = Form(EDITORS["agenda preferences"], made)
    before = form.open(admin_client, "city_name")
    ok(lee.put(form.save_url, json={"city_name": THEIRS, "meeting_location": THEIRS}))
    ok(agree(admin_client, "PUT", form.save_url, json={"city_name": MINE, "meeting_location": MINE}, headers=opened(before)))
    assert form.open(lee, "city_name").items() >= {"city_name": MINE, "meeting_location": MINE}.items()


def test_a_yes_is_only_for_the_text_that_was_shown(admin_client, lee, made):
    form = Form(EDITORS["page"], made)
    before = form.open(admin_client, "body")
    ok(form.save(lee, "body", THEIRS))
    asked = question(form.save(admin_client, "body", MINE, before))
    ok(form.save(lee, "body", "A third text"))
    again = admin_client.patch(form.save_url, json={"body": MINE}, headers={**opened(before), **yes(asked)})
    assert any("A third text" in line for line in question(again)["because"])
    assert form.open(lee, "body")["body"] == "A third text"


def test_each_changed_text_is_named_and_a_long_one_starts_at_the_difference(admin_client, lee, made):
    form = Form(EDITORS["agenda item"], made)
    start = "The council talked about the road. " * 20
    ok(admin_client.patch(form.save_url, json={"description": start + "End."}))
    before = form.open(admin_client, "description")
    names = ("title", "description", "presenter", "recommended_motion", "fiscal_impact")
    ok(lee.patch(form.save_url, json={**dict.fromkeys(names, THEIRS), "description": f"{start}{THEIRS}{' and more' * 60}", "presenter": THEIRS}))
    asked = question(admin_client.patch(form.save_url, json={**dict.fromkeys(names, MINE), "description": start + MINE}, headers=opened(before)))
    described, fiscal, presenter, more, cancel = asked["because"]
    assert described.startswith("Description now says: “…") and f"{THEIRS} and more" in described and described.endswith("…”")
    assert described.index("e other person") == len("Description now says: “…") + 40  # both texts go on with "What th"
    assert len(described) < 300
    assert fiscal == f"Fiscal impact now says: “{THEIRS}”" and presenter == f"Presenter now says: “{THEIRS}”"
    assert more == "2 more fields changed." and cancel.startswith("Cancel keeps what you typed")

    three = names[2:]
    before = form.open(admin_client, "presenter")
    ok(lee.patch(form.save_url, json=dict.fromkeys(three, "A third text")))
    asked = question(admin_client.patch(form.save_url, json=dict.fromkeys(three, MINE), headers=opened(before)))
    assert len(asked["because"]) == 4 and not any("more field" in line for line in asked["because"])

    before = form.open(admin_client, "presenter")
    ok(lee.patch(form.save_url, json={"presenter": ""}))
    asked = question(form.save(admin_client, "presenter", MINE, before))
    assert asked["because"][0] == "Presenter is now empty."


def test_the_same_words_with_other_markup_are_only_called_changed(admin_client, lee, made):
    form = Form(EDITORS["page"], made)
    before = form.open(admin_client, "body")
    ok(lee.patch(form.save_url, json={"body": f"<p><strong>{THEIRS}</strong></p>"}))
    asked = question(form.save(admin_client, "body", f"<p>{THEIRS}</p>", before))
    assert "Body was changed." in asked["because"]


def test_a_person_is_named_only_for_this_change_of_this_record(admin_client, lee, made):
    form = Form(EDITORS["page"], made)
    before = form.open(admin_client, "body")
    ok(lee.patch(form.save_url, json={"body": THEIRS}))
    sql("DELETE FROM core_audit_log")
    changed = sql("SELECT updated_at FROM city_pages WHERE id = %s", form.id)[0]

    def named(who, record, seconds):
        sql("INSERT INTO core_audit_log (actor_username, action, target_type, target_id, created_at) "
            "VALUES (%s, 'pages.update', 'city_pages', %s, %s + make_interval(secs => %s))", who, str(record), changed, seconds)
        first = question(form.save(admin_client, "body", MINE, before))["because"][0]
        return first.split(" was the last")[0] if "was the last" in first else ""

    assert named("early", form.id, -5.1) == ""
    assert named("kim", form.id, -5) == "kim"
    assert named("other", form.id + 1, 1) == "kim"


def test_planning_details_and_form_answers_are_compared_one_by_one(admin_client, applicant_client, lee):
    permit = make_permit(admin_client, applicant_client)
    url = f"/api/permits/{permit['id']}"
    for whole, mine_name, their_name in (("planning_data", "zoning_district", "conditions_of_approval"), ("custom_data", "Año", "owner_name")):
        before = {mine_name: "", their_name: ""}
        ok(lee.patch(url, json={whole: {their_name: THEIRS}}))
        # A form that sends every answer back would replace the one that this person never saw.
        asked = question(admin_client.patch(url, json={whole: {mine_name: MINE, their_name: ""}}, headers=opened({whole: before})))
        assert asked["title"] == TITLE and lee.user["username"] in asked["because"][0]
        assert asked["because"][1].endswith(f"now says: “{THEIRS}”")
        ok(admin_client.patch(url, json={whole: {mine_name: MINE, their_name: THEIRS}}, headers=opened({whole: before})))
        # An answer that only the other person's form had is not sent, and stays.
        ok(lee.patch(url, json={whole: {their_name: "Metal"}}))
        ok(admin_client.patch(url, json={whole: {mine_name: THEIRS}}, headers=opened({whole: {mine_name: MINE}})))
        assert ok(admin_client.get(url))[whole].items() >= {mine_name: THEIRS, their_name: "Metal"}.items()
    # An answer that has the name of a detail of the permit is not that detail.
    ok(admin_client.patch(url, json={"owner_name": MINE}, headers=opened({"owner_name": ok(admin_client.get(url))["owner_name"]})))


def test_an_applicants_answers_are_compared_and_kept_one_by_one(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client)
    sql("UPDATE permits SET status = 'draft', custom_data = %s WHERE id = %s", json.dumps({"roof": "Slate", "site": "Flat"}), permit["id"])
    url, read = f"/api/permits/{permit['id']}/draft", f"/api/permits/{permit['id']}"
    before = ok(applicant_client.get(read))
    ok(admin_client.patch(url, json={"custom_data": {"roof": "Metal", "owner_name": "Lee"}}))
    # Another answer than the one that was changed asks nothing, and loses nothing.
    ok(applicant_client.patch(url, json={"custom_data": {"site": "Steep"}, "owner_name": MINE}, headers=opened(before)))
    assert ok(applicant_client.get(read))["custom_data"] == {"roof": "Metal", "owner_name": "Lee", "site": "Steep"}

    asked = question(applicant_client.patch(url, json={"custom_data": {"roof": "Tiles"}}, headers=opened(before)))
    assert asked["title"] == TITLE and asked["because"][0] == "Roof now says: “Metal”"
    ok(agree(applicant_client, "PATCH", url, json={"custom_data": {"roof": "Tiles"}}, headers=opened(before)))
    ok(applicant_client.patch(url, json={"project_name": "Porch"}))  # a save without answers
    assert ok(applicant_client.get(read))["custom_data"] == {"roof": "Tiles", "owner_name": "Lee", "site": "Steep"}


def test_an_applicant_is_told_of_the_change_but_not_who_made_it(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client)
    sql("UPDATE permits SET status = 'draft' WHERE id = %s", permit["id"])
    url = f"/api/permits/{permit['id']}/draft"
    before = ok(applicant_client.get(f"/api/permits/{permit['id']}"))
    ok(admin_client.patch(url, json={"project_description": THEIRS}))
    asked = question(applicant_client.patch(url, json={"project_description": MINE}, headers=opened(before)))
    assert asked["because"][0] == f"Project description now says: “{THEIRS}”"


@pytest.mark.parametrize("header", ["", "body", "body:", ":,:", "password_hash:00000000", quote("body\n") + ":00000000", "nothing:00000000"])
def test_a_header_that_says_nothing_asks_nothing(header, admin_client, made):
    form = Form(EDITORS["page"], made)
    ok(admin_client.patch(form.save_url, json={"body": THEIRS}))
    ok(admin_client.patch(form.save_url, json={"body": MINE}, headers={"X-Opened": header}))


def test_a_secret_is_never_shown(monkeypatch):
    from app.saving import two_editors
    from app.saving.two_editors import _NOT_TYPED

    monkeypatch.setattr(two_editors, "sent_header", lambda name: "%70assword_hash:00000000,b%6Fdy:00000000")
    assert two_editors.opened_marks() == {"body": "00000000"}
    assert all(_NOT_TYPED.search(name) for name in ("password_hash", "api_key", "webhook_secret", "reset_token"))
    assert not any(_NOT_TYPED.search(name) for name in ("body", "notes", "keywords", "minutes_motion_by"))


def test_the_same_formula_typed_another_way_is_no_change_to_ask_about(admin_client, lee, made):
    form = Form(EDITORS["permit item"], made)
    before = form.open(admin_client, "fee_formula")
    ok(form.agree(lee, "fee_formula", "$5.00 per $1,000.00 of value"))
    ok(form.save(admin_client, "fee_formula", "5 per 1000 of value", before))
