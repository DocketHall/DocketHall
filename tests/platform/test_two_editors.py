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

from urllib.parse import quote

import pytest
from tests.support.one_of_each import one_of_each
from tests.support.payments import make_permit, ok, sql
from tests.support.permits import sign_up
from tests.support.questions import agree, question, yes
from tests.support.two_editors import EDITORS, LISTS, MINE, THEIRS, opened, said

TITLE = "This was changed after you opened it. Replace the other text with yours?"
# The log keeps no entry of its own for these, or keeps it under the meeting or by another name.
_NOT_NAMED = {"agenda item", "agenda paper", "backlog item", "agenda preferences", "meeting and minutes", "council proposal", "document template"}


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
        sent = {**self.also, name: text}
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
    return one_of_each(*users)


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
        assert isinstance(theirs, list) or THEIRS in " ".join(asked["because"]), (name, asked)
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
            record = {"now": form.open(who, name), "before": before, "own save": {name: theirs}, "nothing": None}[opened_with]
            res = form.save(who, name, text, record)
            if res.status_code == 409:
                asked.append((name, text, res.json().get("question", res.text)))
                ok(form.agree(who, name, text, record))
            else:
                ok(res)
    assert [q for q in asked if q[2]["title"] == TITLE] == []


def test_a_change_to_another_field_or_by_a_job_is_no_change_to_this_one(admin_client, lee, made):
    form = Form(EDITORS["page"], made)
    before = form.open(admin_client, "body")
    ok(form.save(lee, "summary", THEIRS, before))
    sql("UPDATE city_pages SET updated_at = now() + interval '1 hour' WHERE id = %s", form.id)
    ok(form.save(admin_client, "body", MINE, before))
    after = form.open(lee, "body")
    assert after["summary"] == THEIRS and after["body"] == MINE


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
        # The form sends every answer back, so the one that this person never saw would be lost.
        asked = question(admin_client.patch(url, json={whole: {mine_name: MINE, their_name: ""}}, headers=opened(before)))
        assert asked["title"] == TITLE and lee.user["username"] in asked["because"][0]
        assert asked["because"][1].endswith(f"now says: “{THEIRS}”")
        ok(admin_client.patch(url, json={whole: {mine_name: MINE, their_name: THEIRS}}, headers=opened(before)))
    # An answer that has the name of a detail of the permit is not that detail.
    ok(admin_client.patch(url, json={"owner_name": MINE}, headers=opened({"owner_name": ok(admin_client.get(url))["owner_name"]})))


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


def test_a_secret_is_never_shown():
    from app.two_editors import _NOT_TYPED

    assert all(_NOT_TYPED.search(name) for name in ("password_hash", "api_key", "webhook_secret", "reset_token"))
    assert not any(_NOT_TYPED.search(name) for name in ("body", "notes", "keywords", "minutes_motion_by"))
