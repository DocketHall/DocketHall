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


"""Lists of complaints: what each entry holds, how many are sent, and how much work the database does for them."""

import pytest

from tests.support.complaints import attach, count_queries, file_complaint, say, staff, start_work
from tests.support.payments import ok, sql

URL = "/api/complaints"


def busy_case(admin, resident):
    """A complaint with a message, a file and an inspection of its own."""
    made = file_complaint(resident)
    ok(say(admin, made, f"About {made['complaint_number']}"), 201)
    ok(attach(admin, made, name=f"{made['id']}.txt", is_confidential="false"))
    start_work()
    ok(admin.post(f"{URL}/{made['id']}/reinspections", json={"outcome": "scheduled", "notes": f"Visit {made['id']}"}), 201)
    return made


@pytest.mark.parametrize("path", ["/public-log", "/mine", ""])
def test_a_longer_list_takes_no_more_queries(admin_client, applicant_client, monkeypatch, path):
    def fetch():
        return ok((applicant_client if path == "/mine" else admin_client).get(URL + path))["items"]

    def add(number):
        section = sql("INSERT INTO code_sections (chapter_id, section_number, title) VALUES (%s, %s, 'Grass') RETURNING id", chapter, number)
        sql("UPDATE complaints SET code_section_id = %s WHERE id = %s", section[0], busy_case(admin_client, applicant_client)["id"])

    chapter = sql("INSERT INTO code_chapters (code_prefix, title) VALUES ('9', 'Yards') RETURNING id")[0]
    add("9.1")
    assert len(fetch()) == 1
    alone = count_queries(monkeypatch, fetch)
    for number in ("9.2", "9.3", "9.4"):
        add(number)
    assert len(fetch()) == 4
    assert count_queries(monkeypatch, fetch) == alone


def test_every_entry_has_its_own_details(admin_client, applicant_client):
    made = [busy_case(admin_client, applicant_client) for _ in range(3)][::-1]
    files = [[f"{m['id']}.txt"] for m in made]
    texts = [[f"About {m['complaint_number']}"] for m in made]
    for client, path in ((admin_client, ""), (applicant_client, "/mine")):
        items = ok(client.get(URL + path))["items"]
        assert [[d["filename"] for d in i["documents"]] for i in items] == files
        assert [[m["body"] for m in i["messages"]] for i in items] == texts
        assert all(m["complaint_number"] in i["activity"][-1]["note"] for m, i in zip(made, items, strict=True))
    queue = ok(admin_client.get(URL))["items"]
    assert [[r["notes"] for r in i["reinspections"]] for i in queue] == [[f"Visit {m['id']}"] for m in made]
    log = ok(admin_client.get(f"{URL}/public-log"))["items"]
    assert [[d["filename"] for d in i["documents"]] for i in log] == files


def test_my_complaints_stop_at_two_hundred(applicant_client):
    me = ok(applicant_client.get("/api/me"))["id"]
    sql("INSERT INTO complaints (complaint_number, complainant_user_id) SELECT 'CMP-' || n, %s FROM generate_series(1, 201) n", me)
    items = ok(applicant_client.get(f"{URL}/mine"))["items"]
    assert (len(items), items[0]["complaint_number"], items[-1]["complaint_number"]) == (200, "CMP-201", "CMP-2")


def test_the_public_log_comes_in_pages(anon_client):
    ids = [file_complaint(anon_client)["id"] for _ in range(3)][::-1]
    start_work()

    def page(**params):
        return anon_client.get(f"{URL}/public-log", params=params)

    assert [i["id"] for i in ok(page(limit=2))["items"]] == ids[:2]
    assert [i["id"] for i in ok(page(limit=2, offset=2))["items"]] == ids[2:]
    assert page(limit=201).status_code == 422


def test_the_public_log_leaves_out_confidential_files_and_staff_notes(admin_client, anon_client):
    made = file_complaint(anon_client)
    ok(attach(admin_client, made, name="open.txt", is_confidential="false"))
    ok(attach(admin_client, made, name="closed.txt", is_confidential="true"))
    ok(say(admin_client, made, "Between us", is_internal=True), 201)
    start_work()
    (item,) = ok(anon_client.get(f"{URL}/public-log"))["items"]
    assert [d["filename"] for d in item["documents"]] == ["open.txt"]
    assert [a["action"] for a in item["activity"]] == ["document_uploaded", "submitted"]


def test_staff_find_a_case_by_the_complainants_email_or_phone(api_app, admin_client, anon_client):
    made = file_complaint(anon_client, complainant_email="heron@example.org", complainant_phone="555-010-7788")
    without = staff(api_app, "complaints.manage")
    for text in ("heron@example.org", "7788"):
        assert [c["id"] for c in ok(admin_client.get(URL, params={"q": text}))["items"]] == [made["id"]]
        assert ok(without.get(URL, params={"q": text}))["items"] == []
