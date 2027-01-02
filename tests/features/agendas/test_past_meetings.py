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
"""Files of meetings from before the city used DocketHall: what their names say, and where they go."""
import io
from datetime import date, timedelta
import shutil

import pytest
from PIL import Image, ImageDraw, ImageFont

from app.db import pool
from app.modules.agendas import meeting_queries, past_meetings, scan_queue
from app.modules.agendas.file_names import LOOKS_CLOSED, heading_day, read_heading, read_name
from app.modules.agendas.pages_text import joined, with_pages
from tests.support.agendas import finalize, get_agenda, make_agenda, patch_agenda
from tests.support.integrations import audits, staff, stored
from tests.support.office import archive
from tests.support.payments import ok, sql
from tests.support.permits import pdf_text
from tests.support.platform import blank_pdf

BOARDS = ["City Council", "Parks Committee", "Planning Commission"]
TODAY = date(2026, 6, 1)
ROUTE = "/api/agendas/past-meetings"


def read(name, boards=BOARDS):
    return read_name(name, boards, TODAY)


@pytest.mark.parametrize(("name", "day", "body", "kind"), [
    ("Agenda-Packet-Jul-9-2019.pdf", date(2019, 7, 9), "", "packet"),
    ("Council-Minutes-for-June-9-2020.pdf", date(2020, 6, 9), "City Council", "minutes"),
    ("May-8-2012.docx", date(2012, 5, 8), "", None),
    ("2025_01_14-City-Council-Meeting-Packet.pdf", date(2025, 1, 14), "City Council", "packet"),
    ("26.05.12-City-Council-Agenda-and-Packet-1.pdf", date(2026, 5, 12), "City Council", "packet"),
    ("February-14-2012-Regular-Meeting-Part-3-of-3.pdf", date(2012, 2, 14), "", "attachment"),
    ("Planning agenda 3rd Sept. 2014.docx", date(2014, 9, 3), "Planning Commission", "attachment"),
    ("minutes_20190709.PDF", date(2019, 7, 9), "", "minutes"),
    ("City-Council-Agenda-Packet-26.04.14-1.pdf", date(2026, 4, 14), "City Council", "packet"),
    ("Draft-Minutes-5.28.26.pdf", date(2026, 5, 28), "", "minutes"),
    ("Old site/Planning Commission/2019 Minutes/May 8, 2019.pdf", date(2019, 5, 8), "Planning Commission", "minutes"),
    ("Parks/Council minutes/05-28-2019 agenda.pdf", date(2019, 5, 28), "City Council", "packet"),
    ("07-09-2019 parks minutes.pdf", date(2019, 7, 9), "Parks Committee", "minutes"),
])
def test_a_name_suggests_the_day_the_board_and_the_kind(name, day, body, kind):
    found = read(name)
    assert (found.meeting_date, found.body, found.file_kind) == (day, body, kind)
    assert not found.special and not found.notes and not found.problem


@pytest.mark.parametrize(("name", "day"), [
    ("2022 Planning Commission Minutes/Feb-24-Agenda-Packet.pdf", date(2022, 2, 24)),
    ("2013 Minutes/05/April-9.pdf", date(2013, 4, 9)),
    ("2013 Minutes/April-9-2012.pdf", date(2012, 4, 9)),  # the name itself says the year
    ("2013 Minutes/April-2012-9-May-8.pdf", None),
    ("2012 to 2013/April-9.pdf", None),
    ("2024/05/April-9.pdf", None),  # when it was put on the website
    ("2013 Minutes/April 9 and May 8.pdf", None),
    ("2013 Minutes/February 30.pdf", None),
    ("2026 Minutes/July 7.pdf", None),  # not over yet
    ("April-9.pdf", None),
])
def test_a_folder_gives_the_year_that_the_name_leaves_out(name, day):
    assert read(name).meeting_date == day


@pytest.mark.parametrize("name", [
    "05-06-12 agenda.pdf",  # May or June, 2012 or 2005
    "February-30-2012.pdf",
    "Minutes June 1 2010 and July 6 2010.pdf",
    "08_08_26-City-Council-Meeting-Agenda.pdf",  # 2026 or 2008
    "1.2.3.26 agenda.pdf",
    "May 8 2012/agenda.pdf",  # a folder can hold many days
    "Agenda July 7 2026.pdf",  # not over yet
    "Resolution 120190709.pdf",
    "scan0042.pdf",
])
def test_a_day_that_is_not_sure_is_left_out(name):
    assert read(name).meeting_date is None


def test_a_board_or_kind_that_is_not_sure_is_left_out():
    assert read("Council and Parks joint agenda.pdf").body == ""
    assert read("Water board agenda.pdf", ["Water Board", "Water Commission"]).body == "Water Board"
    assert read("Water agenda.pdf", ["Water Board", "Water Commission"]).body == ""
    assert read("Agenda with minutes.pdf").file_kind is None


def test_a_name_shows_a_special_or_closed_meeting_and_an_old_word_file():
    special = read("August-16-2010-Special-Meeting-at-5ː00pm.pdf")
    assert (special.meeting_date, special.special) == (date(2010, 8, 16), True)
    assert read("Closed-Session-Minutes-May-1-2012.pdf").notes == [LOOKS_CLOSED]
    assert "save it as a PDF" in read("May-8-2012.doc").problem


AGENDA = """          REGULAR MEETING OF CITY COUNCIL
              City of Birchwood Village
        Tuesday, May 12th, 2026 at 6:45 PM
   AGENDA      Public Forum: speakers get 3 minutes"""


@pytest.mark.parametrize(("text", "day", "body", "kind", "special"), [
    (AGENDA, date(2026, 5, 12), "City Council", "packet", False),
    ("MINUTES OF THE SPECIAL MEETING OF THE PLANNING COMMISSION September 4th, 2025 6:45 P.M.", date(2025, 9, 4), "Planning Commission", "minutes", True),
    ("Agenda. Approval of the minutes of the May 5, 2025 meeting and of June 2, 2025", None, "", None, False),
    ("Minutes of the council " + "x " * 400 + "May 12, 2026 special agenda", None, "City Council", "minutes", False),
    ("Agenda " + "x " * 150 + "a special permit", None, "", "packet", False),
    ("", None, "", None, False),
])
def test_the_heading_of_a_document_says_what_its_name_does_not(text, day, body, kind, special):
    found = read_heading("001.-Packet.pdf", text, BOARDS, TODAY)
    assert (found.meeting_date, found.body, found.file_kind, found.special) == (day, body, kind, special)
    assert heading_day(text, TODAY) == day and not found.notes


def test_a_heading_shows_a_closed_meeting():
    assert read_heading("a.pdf", "Closed session of the council", BOARDS, TODAY).notes == [LOOKS_CLOSED]


@pytest.fixture(autouse=True)
def _no_past_meetings(api_client):
    sql("DELETE FROM agendas WHERE meeting_date < '2015-01-01'")
    yield
    sql("DELETE FROM agendas WHERE meeting_date < '2015-01-01'")


@pytest.fixture()
def clerk(api_client, monkeypatch):
    monkeypatch.setattr("app.pdf_accessibility.companions.enforce_pdf_upload_policy", lambda *_, **__: None)  # tested on its own
    return staff("agendas.manage")


_made = iter(range(1, 10_000))


def a_pdf():
    """Another file each time."""
    return blank_pdf() + b"\n% " + str(next(_made)).encode()


def send(client, raw=None, name="a.pdf", **fields):
    values = {"meeting_date": "2012-05-08", "body": "City Council", "file_kind": "packet", **fields}
    return client.post(f"{ROUTE}/files", data=values, files={"file": (name, raw or a_pdf(), "application/octet-stream")})


def rows(query, *params):
    with pool.connection() as conn:
        return [tuple(r) for r in conn.execute(query, params).fetchall()]


def word_file():
    words = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    return archive({"word/document.xml": f'<w:document xmlns:w="{words}"><w:body><w:p><w:r><w:t>Sample agenda</w:t></w:r></w:p></w:body></w:document>'})


def test_only_staff_who_manage_agendas_import(api_client, anon_client):
    for client, status in ((anon_client, 401), (staff("agendas.view"), 403)):
        assert client.post(f"{ROUTE}/read-names", json={"names": ["a.pdf"]}).status_code == status
        assert send(client).status_code == status


def test_the_names_are_read_with_the_boards_of_the_city(clerk):
    [found] = ok(clerk.post(f"{ROUTE}/read-names", json={"names": ["Council-Minutes-June-9-2020.pdf"]}))["files"]
    assert found == {"name": "Council-Minutes-June-9-2020.pdf", "meeting_date": "2020-06-09", "body": "City Council",
                     "file_kind": "minutes", "special": False, "notes": [], "problem": ""}


def look_inside(client, raw, name="001.-Packet.pdf"):
    return client.post(f"{ROUTE}/read-heading", files={"file": (name, raw, "application/octet-stream")})


def test_a_scan_is_looked_into_for_its_day_and_nothing_is_saved(clerk, ocr):
    files = stored()
    found = ok(look_inside(clerk, scan("City Council minutes of the meeting of May 8, 2012")))
    assert (found["name"], found["meeting_date"], found["body"]) == ("001.-Packet.pdf", "2012-05-08", "City Council")
    assert stored() == files and not rows("SELECT 1 FROM agendas WHERE meeting_date = '2012-05-08'")


def test_only_a_pdf_is_looked_into_and_only_by_staff_who_manage_agendas(clerk, anon_client, monkeypatch):
    assert look_inside(clerk, word_file(), "a.docx").status_code == 400
    assert look_inside(anon_client, a_pdf()).status_code == 401 and look_inside(staff("agendas.view"), a_pdf()).status_code == 403
    monkeypatch.setattr("app.auth.config.is_demo_mode", lambda: True)
    assert look_inside(clerk, a_pdf()).status_code == 403


def test_a_file_that_gives_another_day_is_added_with_a_warning(clerk, monkeypatch):
    monkeypatch.setattr("app.modules.agendas.past_meetings.extract_pdf_text", lambda _raw: "Agenda of June 12, 2012")
    added = ok(send(clerk))
    assert added["added"] and "12 Jun 2012" in added["notes"][0]
    assert "12 Jun 2012" in history(added["agenda_id"])[-1]
    assert ok(send(clerk, meeting_date="2012-06-12"))["notes"] == []


def test_the_files_of_one_meeting_share_a_draft_that_nobody_is_told_of(clerk, api_client):
    mail = sql("SELECT count(*) FROM core_outbox")
    first = ok(send(clerk, name="packet.pdf"))
    assert ok(send(clerk, name="minutes.pdf", file_kind="minutes"))["agenda_id"] == first["agenda_id"]
    other = [ok(send(clerk, special="true")), ok(send(clerk, meeting_date="2012-06-12")), ok(send(clerk, body="Parks Committee"))]
    assert len({first["agenda_id"], *(o["agenda_id"] for o in other)}) == 4
    agenda = get_agenda(clerk, first["agenda_id"])
    assert (agenda["title"], agenda["meeting_date"], agenda["meeting_time"]) == ("Regular Meeting", "2012-05-08", "")
    assert (agenda["uploaded_packet_name"], agenda["uploaded_minutes_name"]) == ("packet.pdf", "minutes.pdf")
    assert agenda["finalized_at"] is None and agenda["minutes_status"] == "draft"
    for address in ("", "/packet.pdf", "/minutes.pdf"):
        assert api_client.get(f"/api/agendas/public/{first['agenda_id']}{address}").status_code in (403, 404)
    assert sql("SELECT count(*) FROM core_outbox") == mail
    assert [a[1] for a in audits("agenda.") if a[3] == str(first["agenda_id"])] == ["agenda.created", *["agenda.past_file_added"] * 2]


@pytest.mark.parametrize("kind", ["packet", "minutes"])
def test_a_second_file_of_a_kind_replaces_nothing(clerk, kind):
    agenda = ok(send(clerk, name="first.pdf", file_kind=kind))["agenda_id"]
    files = stored()
    refused = send(clerk, name="second.pdf", file_kind=kind)
    assert refused.status_code == 409 and "first.pdf" in refused.json()["detail"]
    assert stored() == files and get_agenda(clerk, agenda)[f"uploaded_{kind}_name"] == "first.pdf"


@pytest.mark.parametrize("kind", ["packet", "minutes", "attachment"])
def test_the_same_file_is_imported_once(clerk, kind):
    raw = a_pdf()
    first = ok(send(clerk, raw, file_kind=kind))
    files = stored()
    again = ok(send(clerk, raw, name="renamed.pdf", file_kind=kind, meeting_date="2012-06-12"))
    assert first["added"] and not again["added"] and again["agenda_id"] == first["agenda_id"]
    assert stored() == files and not rows("SELECT 1 FROM agendas WHERE meeting_date = '2012-06-12'")


def test_parts_and_word_files_are_attached_in_order_and_make_the_packet(clerk, monkeypatch):
    monkeypatch.setattr("app.pdf_accessibility.companions.enforce_document_upload_policy", lambda *_, **__: None)
    agenda = ok(send(clerk, name="Part-1.pdf", file_kind="attachment"))["agenda_id"]
    ok(send(clerk, word_file(), name="Part-2.docx", file_kind="attachment"))
    [item] = get_agenda(clerk, agenda)["items"]
    assert [d["filename"] for d in item["documents"]] == ["Part-1.pdf", "Part-2.docx"]
    assert "Sampleagenda" in pdf_text(clerk.get(f"/api/agendas/{agenda}/packet.pdf").content)
    assert "not the items and files" in ok(send(clerk))["notes"][0]


def test_minutes_in_a_word_file_become_a_pdf_once(clerk):
    raw = word_file()
    sql("DELETE FROM agendas WHERE uploaded_minutes_name = 'May 8.pdf'")
    added = ok(send(clerk, raw, name="May 8.docx", file_kind="minutes"))
    assert added["added"] and "made into a PDF" in added["notes"][0]
    made = clerk.get(f"/api/agendas/{added['agenda_id']}/minutes.pdf").content
    assert made.startswith(b"%PDF") and "Sampleagenda" in pdf_text(made)
    assert sql("SELECT uploaded_minutes_name LIKE '%%.pdf' FROM agendas WHERE id = %s", added["agenda_id"])[0]
    assert ".docx" in history(added["agenda_id"])[-1]
    assert not ok(send(clerk, raw, name="May 8.docx", file_kind="minutes"))["added"]


def test_the_items_of_another_meeting_are_not_what_a_packet_hides(admin_client, clerk):
    make_agenda(admin_client, "Budget", "Trees")
    assert ok(send(clerk))["notes"] == []


def test_the_files_of_two_meetings_stay_apart(clerk, ocr):
    """Each has an item of the same name, and each packet its own place among the scans."""
    sql("DELETE FROM agenda_scan_queue")
    made = {day: ok(send(clerk, name=f"{day}.pdf", file_kind="attachment", meeting_date=day))["agenda_id"] for day in ("2012-05-08", "2012-06-12")}
    for day, agenda in made.items():
        [item] = get_agenda(clerk, agenda)["items"]
        assert [d["filename"] for d in item["documents"]] == [f"{day}.pdf"]
        ok(send(clerk, scan(f"Words of {day}"), meeting_date=day))
    scan_queue.read_next_scan()
    assert len(in_queue()) == 1
    scan_queue.read_next_scan()
    for day, agenda in made.items():
        assert day in sql("SELECT uploaded_packet_text FROM agendas WHERE id = %s", agenda)[0]
    assert not in_queue()


def test_an_attachment_beside_an_uploaded_packet_says_that_residents_do_not_get_it(clerk):
    ok(send(clerk))
    assert "not the items and files" in ok(send(clerk, file_kind="attachment"))["notes"][0]


@pytest.mark.parametrize(("name", "fields", "said"), [
    ("old.doc", {}, "save it as a PDF"),
    ("packet.docx", {}, "must be a PDF"),
    ("sheet.csv", {"file_kind": "attachment"}, "PDF"),
    ("a.pdf", {"body": "No Such Board"}, "configured"),
    ("a.pdf", {"meeting_date": str(date.today() + timedelta(days=3))}, "not come yet"),
])
def test_what_cannot_be_imported_is_refused_with_the_reason(clerk, name, fields, said):
    files = stored()
    refused = send(clerk, word_file() if name == "packet.docx" else b"a,b\n1,2\n" if name == "sheet.csv" else None, name=name, **fields)
    assert refused.status_code == 400 and said in refused.text
    assert stored() == files


def test_a_file_never_joins_what_residents_can_read(admin_client, clerk):
    """Also not an agenda that publishes by itself, or minutes that are approved."""
    agenda = make_agenda(admin_client, meeting_date="2012-05-08")["id"]
    sql("UPDATE agendas SET scheduled_publish_at = now() + interval '1 day' WHERE id = %s", agenda)
    assert send(clerk).status_code == 409
    sql("UPDATE agendas SET scheduled_publish_at = NULL WHERE id = %s", agenda)
    finalize(admin_client, agenda)
    for kind in ("packet", "attachment"):
        assert send(clerk, file_kind=kind).status_code == 409
    assert ok(send(clerk, file_kind="minutes"))["agenda_id"] == agenda
    sql("UPDATE agendas SET uploaded_minutes_key = '' WHERE id = %s", agenda)
    patch_agenda(admin_client, agenda, minutes_status="approved")
    assert send(clerk, file_kind="minutes").status_code == 409


def test_two_agendas_of_one_meeting_are_left_to_a_person(admin_client, clerk):
    made = [make_agenda(admin_client, meeting_date="2012-05-08")["id"] for _ in range(2)]
    refused = send(clerk)
    assert refused.status_code == 409 and "2 agendas" in refused.json()["detail"]
    sql("UPDATE agendas SET cancelled_at = now() WHERE id = %s", made[0])
    assert ok(send(clerk))["agenda_id"] == made[1]


@pytest.mark.parametrize("word", [False, True])
def test_a_city_that_refuses_unreadable_files_refuses_them_here_unless_an_administrator_says_why(admin_client, word):
    before = sql("SELECT publish_policy FROM pdf_accessibility_settings")[0]
    sql("UPDATE pdf_accessibility_settings SET publish_policy = 'strict'")
    try:
        raw = word_file() if word else a_pdf()
        what = {"name": "a.docx", "file_kind": "attachment"} if word else {}
        why = {"reason": "An old file, kept as it was"}
        assert send(admin_client, raw, **what).status_code == 422
        assert send(staff("agendas.manage"), raw, **what, **why).status_code == 422
        ok(send(admin_client, raw, **what, **why))
        assert audits("pdf.accessibility_override")
    finally:
        sql("UPDATE pdf_accessibility_settings SET publish_policy = %s", before)


def test_nothing_is_imported_in_a_demo(clerk, monkeypatch):
    monkeypatch.setattr("app.auth.config.is_demo_mode", lambda: True)
    assert send(clerk).status_code == 403


# ------------------------------------------------------------------ scans


SCANNED: dict[bytes, str] = {}


@pytest.fixture()
def ocr(monkeypatch):
    """Stands in for OCR, as the test machine may have none: it finds the words that scan() drew."""
    for reader in (scan_queue, past_meetings):
        monkeypatch.setattr(reader, "extract_pdf_document", lambda raw, **_: {"pages_text": [SCANNED[raw]], "used_ocr": True, "unread_pages": []})


def scan(text):
    picture = Image.new("RGB", (1100, 600), "white")
    ImageDraw.Draw(picture).text((50, 80), text, fill="black", font=ImageFont.load_default(size=30))
    out = io.BytesIO()
    picture.save(out, format="PDF", resolution=130)
    SCANNED[out.getvalue()] = text
    return out.getvalue()


@pytest.fixture()
def waiting(clerk):
    """An agenda with scanned minutes, which are all that waits."""
    sql("DELETE FROM agenda_scan_queue")
    yield ok(send(clerk, scan("Closed session minutes about the sidewalk"), file_kind="minutes"))["agenda_id"]
    sql("DELETE FROM agenda_scan_queue")


def in_queue():
    return rows("SELECT attempts FROM agenda_scan_queue")


def history(agenda):
    return [note for (note,) in rows("SELECT note FROM agenda_status_log WHERE agenda_id = %s ORDER BY id", agenda)]


def test_a_scan_is_read_in_the_background_and_then_found_by_its_words(waiting, ocr):
    assert sql("SELECT uploaded_minutes_text FROM agendas WHERE id = %s", waiting) == ("",)
    assert scan_queue.read_next_scan() == 1
    assert "sidewalk" in sql("SELECT uploaded_minutes_text FROM agendas WHERE id = %s", waiting)[0]
    assert LOOKS_CLOSED in history(waiting) and not in_queue()


@pytest.mark.skipif(not shutil.which("tesseract"), reason="tesseract binary not installed")
def test_a_scan_is_read_with_the_real_ocr(waiting):
    assert scan_queue.read_next_scan() == 1
    assert "sidewalk" in sql("SELECT uploaded_minutes_text FROM agendas WHERE id = %s", waiting)[0]


def test_the_words_of_a_replaced_scan_are_not_kept(waiting, ocr):
    sql("UPDATE agendas SET uploaded_minutes_key = 'agendas/other.pdf', uploaded_minutes_text = 'new' WHERE id = %s", waiting)
    scan_queue.read_next_scan()
    assert sql("SELECT uploaded_minutes_text FROM agendas WHERE id = %s", waiting) == ("new",) and not in_queue()


def test_a_scan_that_keeps_failing_is_given_up_on_and_the_history_says_so(waiting, monkeypatch):
    def broken(_raw, **_):
        raise RuntimeError("no luck")

    monkeypatch.setattr(scan_queue, "extract_pdf_document", broken)
    for attempt in range(1, scan_queue.MAX_ATTEMPTS):
        assert scan_queue.read_next_scan() == 0 and [r[0] for r in in_queue()] == [attempt]
        assert scan_queue.read_next_scan() == 0 and [r[0] for r in in_queue()] == [attempt]  # it waits first
        sql("UPDATE agenda_scan_queue SET next_attempt_at = now()")
    scan_queue.read_next_scan()
    assert not in_queue() and "could not be read" in history(waiting)[-1]


def test_a_scan_waits_while_ocr_is_busy(waiting, monkeypatch):
    monkeypatch.setattr(scan_queue, "extract_pdf_document", lambda _raw, **_: {"pages_text": [""], "used_ocr": False, "unread_pages": [1]})
    assert scan_queue.read_next_scan() == 0 and [r[0] for r in in_queue()] == [1]


def read_as(monkeypatch, *answers):
    """Let the next readings answer this. Returns the pages that each one was asked for."""
    asked, left = [], list(answers)

    def extract(_raw, ocr_pages=None):
        asked.append(ocr_pages)
        pages, unread = left.pop(0)
        return {"pages_text": pages, "used_ocr": True, "unread_pages": unread}

    monkeypatch.setattr(scan_queue, "extract_pdf_document", extract)
    return asked


def minutes_text(agenda):
    return sql("SELECT uploaded_minutes_text FROM agendas WHERE id = %s", agenda)[0]


def test_a_long_scan_is_read_in_parts_and_its_pages_stay_in_order(waiting, monkeypatch):
    asked = read_as(
        monkeypatch,
        (["one", "", "typed", "", ""], [2, 4, 5]),
        # Page 1 was read before, so this time it is not asked for.
        (["", "two", "typed", "", ""], [1, 4, 5]),
        (["", "", "typed", "four", ""], [1, 2, 5]),
        (["", "", "typed", "", ""], [1, 2, 4, 5]),
    )
    assert scan_queue.read_next_scan() == 1 and minutes_text(waiting) == "one\f\ftyped" and in_queue()
    assert scan_queue.read_next_scan() == 1 and minutes_text(waiting) == "one\ftwo\ftyped" and in_queue()
    scan_queue.read_next_scan()
    scan_queue.read_next_scan()  # page 5 is asked for once more, and cannot be read
    assert asked == [None, [2, 4, 5], [4, 5], [5]]
    assert minutes_text(waiting) == "one\ftwo\ftyped\ffour" and not in_queue()
    assert "1 page of the minutes could not be read" in history(waiting)[-1]
    assert sum("Read the scanned pages" in note for note in history(waiting)) == 1


def test_a_file_that_replaces_a_long_scan_is_read_from_its_start(waiting, monkeypatch):
    read_as(monkeypatch, (["one", ""], [2]))
    scan_queue.read_next_scan()
    assert rows("SELECT pages_left FROM agenda_scan_queue") == [([2],)]
    with pool.connection() as conn:
        scan_queue.add(conn, waiting, "minutes", "agendas/other.pdf")
    assert rows("SELECT pages_left FROM agenda_scan_queue") == [([],)]


def test_pages_are_put_into_a_text_where_they_belong():
    assert with_pages("", {3: "c"}) == "\f\fc"
    assert with_pages("a\f\fc", {2: " b\x00\fb "}) == "a\fb b\fc"
    assert with_pages("a", {}) == "a" and joined(["", " ", ""]) == ""
    assert len(joined(["x" * 600_000])) == 500_000


@pytest.fixture()
def others(clerk, waiting):
    """What has the same file and waits longer: the minutes of another meeting, and the packet of this one."""
    other = make_agenda(clerk)["id"]
    sql("UPDATE agendas SET uploaded_minutes_key = (SELECT uploaded_minutes_key FROM agendas WHERE id = %s), uploaded_minutes_text = 'kept' WHERE id = %s", waiting, other)
    sql("INSERT INTO agenda_scan_queue (agenda_id, kind, object_key, next_attempt_at) "
        "SELECT v.agenda_id, v.kind, q.object_key, now() + interval '1 day' FROM agenda_scan_queue q, (VALUES (%s::bigint, 'minutes'), (%s, 'packet')) v (agenda_id, kind)",
        other, waiting)
    return [(other, "minutes"), (waiting, "packet")]


def test_reading_a_scan_changes_nothing_else_with_that_file(others, ocr):
    assert scan_queue.read_next_scan() == 1
    assert sql("SELECT uploaded_minutes_text FROM agendas WHERE id = %s", others[0][0]) == ("kept",)
    assert rows("SELECT agenda_id, kind FROM agenda_scan_queue ORDER BY kind") == others


def test_a_scan_that_waits_lets_nothing_else_start_sooner(others, monkeypatch):
    monkeypatch.setattr(scan_queue, "extract_pdf_document", lambda _raw, **_: {"pages_text": [""], "used_ocr": False, "unread_pages": [1]})
    assert scan_queue.read_next_scan() == 0
    assert rows("SELECT agenda_id, kind FROM agenda_scan_queue WHERE next_attempt_at > now() + interval '12 hours' ORDER BY kind") == others


def test_the_next_part_of_a_long_scan_is_kept_for_that_scan_only(waiting, others, monkeypatch):
    read_as(monkeypatch, (["one", ""], [2]))
    assert scan_queue.read_next_scan() == 1
    assert rows("SELECT agenda_id, kind FROM agenda_scan_queue WHERE pages_left = '{}' ORDER BY kind") == others
    with pool.connection() as conn:  # where the next part goes on
        assert [meeting_queries.uploaded_text(conn, agenda, "minutes") for agenda in (waiting, others[0][0])] == ["one", "kept"]
