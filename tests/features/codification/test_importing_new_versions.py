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

"""Importing PDFs into the city code: whose title and text a section gets, and which PDF residents can download after it."""

import io
import zipfile

import pytest
from reportlab.pdfgen import canvas

from app.pdf.ua import render_pdf_ua
from tests.support.payments import ok, sql
from tests.support.permits import pdf_text, stored_files
from tests.support.questions import agree

URL = "/api/codification"
TEN = "No person may park a truck on a residential street after 10 pm on any day of the week."
NINE = TEN.replace("10 pm", "9 pm")


def tagged(heading, *paragraphs) -> bytes:
    """A PDF that passes the accessibility rules, as an office program saves it."""
    return render_pdf_ua(heading or "City code", f"<h1>{heading}</h1>" + "".join(f"<p>{p}</p>" for p in paragraphs))


def untagged(*lines) -> bytes:
    """A PDF with readable text and no tags, which the accessibility rules refuse."""
    out = io.BytesIO()
    page = canvas.Canvas(out)
    for i, line in enumerate(lines):
        page.drawString(72, 720 - 16 * i, line)
    page.save()
    return out.getvalue()


def zipped(**files) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for name, data in files.items():
            archive.writestr(name.replace("_dot_", "."), data)
    return out.getvalue()


def import_files(client, *files, **fields):
    return agree(
        client, "POST", f"{URL}/import-pdfs", data={"commit": "true", **fields},
        files=[("files", (name, data, "application/octet-stream")) for name, data in files],
    )


def only_section(client, name, data):
    out = ok(import_files(client, (name, data), commit="false"))
    [chapter] = out["chapters"]
    [section] = chapter["sections"]
    return section, out["warnings"]


@pytest.mark.parametrize("name, wrong", [("scan0001.pdf", "001"), ("Section-404-Lots.pdf", "404")])
def test_the_number_in_the_heading_comes_before_the_one_in_the_file_name(admin_client, name, wrong):
    out = ok(import_files(admin_client, (name, tagged("Section 1205. Lots", TEN)), commit="false"))
    [chapter] = out["chapters"]
    [section] = chapter["sections"]
    assert (section["section_number"], section["title"]) == ("1205", "Lots")
    by_name = ok(import_files(admin_client, ("Section-1205-Lots.pdf", tagged("Section 1205. Lots", TEN)), commit="false"))
    assert chapter["code_prefix"] == by_name["chapters"][0]["code_prefix"]
    assert out["warnings"] == [f"{name}: numbered 1205 from its heading, not {wrong} from the file name. Check the number."]


@pytest.mark.parametrize("paragraphs", [
    ("Section 403.02. Trucks", TEN), ("Section 12 of the charter applies here.", TEN), ("", TEN),
    ("Section 12. Purpose", TEN, "Section 13. Scope", NINE),
], ids=["a part of the section", "a sentence", "no heading", "two headings"])
def test_the_file_name_gives_the_number_when_no_heading_clearly_does(admin_client, paragraphs):
    out = ok(import_files(admin_client, ("Section-403-Lots.pdf", tagged(*paragraphs)), commit="false"))
    assert not [w for w in out["warnings"] if "from its heading" in w]
    assert out["chapters"][0]["sections"][0]["section_number"] in ("403", "12")


def test_two_files_whose_headings_have_the_same_number_are_not_saved(admin_client):
    files = [("scan0001.pdf", tagged("Section 305. Fences", TEN)), ("scan0002.pdf", tagged("Section 305. Sheds", NINE))]
    res = import_files(admin_client, *files)
    assert res.status_code == 409 and "305 is there 2 times (scan0001.pdf, scan0002.pdf)" in res.json()["detail"]


@pytest.fixture()
def strict(admin_client):
    """The city refuses PDFs that are not accessible."""
    ok(admin_client.put("/api/pdf/settings", json={"publish_policy": "strict"}))


@pytest.mark.parametrize("name", ["403.pdf", "403 Lots.pdf", "Lots ordinance.pdf", "Section-403-parking-lots.pdf", "scan.pdf"])
def test_the_heading_gives_the_title_and_the_text_stays(admin_client, name):
    section, warnings = only_section(admin_client, name, tagged("Section 403. Lots", TEN, "Trucks that make deliveries are exempt."))
    assert (section["title"], warnings) == ("Lots", [])
    assert section["body"].startswith("No person may park") and "deliveries are exempt" in section["body"]
    assert "Section 403" not in section["body"]


def test_a_heading_on_two_lines_is_one_title(admin_client):
    lines = ["Section 403. Parking of trucks and", "trailers", "No person may park a truck here", "after 10 pm."]
    section, _ = only_section(admin_client, "scan.pdf", untagged(*lines))
    assert section["title"].lower() == "parking of trucks and trailers"
    assert section["body"] == "No person may park a truck here after 10 pm."


def test_text_that_starts_with_a_sentence_is_kept_whole(admin_client):
    lines = ["Section 403. No person may park a truck, a trailer or a bus on a street in a residential", "district after 10 pm on any day of the week"]
    section, _ = only_section(admin_client, "Truck parking.pdf", untagged(*lines))
    assert section["title"] == "Truck parking"
    assert section["body"].startswith("No person may park") and section["body"].endswith("day of the week")


def test_a_chapter_heading_does_not_take_the_text_with_it(admin_client):
    section, _ = only_section(admin_client, "rules.pdf", tagged("Chapter 4: Zoning", TEN))
    assert section["title"] == "Zoning" and "after 10 pm" in section["body"]


def test_the_file_name_is_the_title_when_there_is_no_heading(admin_client):
    section, _ = only_section(admin_client, "Section-403-Truck-Parking.pdf", tagged("", TEN))
    assert (section["section_number"], section["title"]) == ("403", "Truck Parking")


def test_a_section_with_no_text_is_named(admin_client):
    section, warnings = only_section(admin_client, "403.pdf", tagged("Section 403. Lots"))
    assert section["body"] == ""
    assert warnings == ["403.pdf: no text was found under the heading of 403. Compare with the PDF and add the text."]
    assert only_section(admin_client, "404.pdf", tagged("Section 404. Reserved"))[1] == []


def published_section(client):
    out = ok(import_files(client, ("401.pdf", tagged("Section 401. Trucks", TEN))))
    assert out["warnings"] == []
    section, key = sql("SELECT id, object_key FROM code_sections WHERE section_number = '401'")
    assert key in stored_files()
    return section, key


def test_a_refused_new_version_takes_the_old_pdf_away(admin_client, anon_client, strict):
    section, old_key = published_section(admin_client)
    out = ok(import_files(admin_client, ("401.pdf", untagged("Section 401. Trucks", NINE))))
    [warning] = out["warnings"]
    assert "401.pdf was not attached" in warning and "earlier PDF was removed because the text changed" in warning
    assert old_key not in stored_files()
    for client in (anon_client, admin_client):
        text = pdf_text(client.get(f"{URL}/sections/{section}/pdf").content)
        assert "9pm" in text and "10pm" not in text


def test_a_refused_file_with_the_same_text_leaves_the_old_pdf(admin_client, anon_client, strict):
    section, old_key = published_section(admin_client)
    before = anon_client.get(f"{URL}/sections/{section}/pdf").content
    out = ok(import_files(admin_client, ("401.pdf", untagged("Section 401. Trucks", TEN))))
    assert "keeps its earlier PDF because the text did not change" in out["warnings"][0]
    assert old_key in stored_files()
    assert anon_client.get(f"{URL}/sections/{section}/pdf").content == before


def test_new_text_in_a_part_of_the_section_takes_its_pdf_away_too(admin_client, anon_client, strict):
    def parts(hour):
        return [f"401.0{i}0. {name}. No {name.lower()} may park after {hour} pm." for i, name in ((1, "Trucks"), (2, "Trailers"))]

    ok(import_files(admin_client, ("401.pdf", tagged("Section 401. Parking", *parts(10)))))
    section, old_key = sql("SELECT id, object_key FROM code_sections WHERE section_number = '401'")
    assert old_key and sql("SELECT count(*) FROM code_sections WHERE parent_id = %s", section) == (2,)
    ok(import_files(admin_client, ("401.pdf", untagged("Section 401. Parking", *parts(9)))))
    assert old_key not in stored_files()
    text = pdf_text(anon_client.get(f"{URL}/sections/{section}/pdf").content)
    assert "9pm" in text and "10pm" not in text


def test_new_text_without_a_file_takes_the_old_pdf_away(admin_client, anon_client):
    section, old_key = published_section(admin_client)
    prefix = sql("SELECT c.code_prefix FROM code_chapters c JOIN code_sections s ON s.chapter_id = c.id WHERE s.id = %s", section)[0]
    chapters = [{"code_prefix": prefix, "sections": [{"section_number": "401", "title": "Trucks", "body": NINE}]}]
    out = ok(agree(admin_client, "POST", f"{URL}/import-tree", json={"chapters": chapters}))
    assert out["warnings"][0].startswith("Section 401: Its earlier PDF was removed")
    assert old_key not in stored_files()
    assert "9pm" in pdf_text(anon_client.get(f"{URL}/sections/{section}/pdf").content)


def test_two_files_with_one_section_number_are_refused(admin_client):
    files = [("a.pdf", tagged("Section 305. Fences", TEN)), ("b.pdf", tagged("Section 305. Sheds", NINE))]
    res = import_files(admin_client, *files)
    assert res.status_code == 409
    assert "305 is there 2 times (a.pdf, b.pdf)" in res.json()["detail"]
    assert sql("SELECT count(*) FROM code_sections WHERE section_number = '305'") == (0,)


@pytest.mark.parametrize(("other", "target", "status"), [("5XX", False, 200), ("3xx", False, 409), ("5XX", True, 409)])
def test_a_number_can_be_used_once_in_each_chapter(admin_client, other, target, status):
    chapter = ok(admin_client.post(f"{URL}/chapters", json={"code_prefix": "9XX", "title": "Rules"}), 201)["id"]
    chapters = [
        {"code_prefix": "3XX", "title": "Land", "sections": [{"section_number": "305", "title": "Fences", "body": TEN}]},
        {"code_prefix": other, "title": "Land", "sections": [
            {"section_number": "306", "title": "Sheds", "children": [{"section_number": "305", "title": "Size", "body": NINE}]},
        ]},
    ]
    body = {"chapters": chapters, "target_chapter_id": chapter if target else None}
    assert agree(admin_client, "POST", f"{URL}/import-tree", json=body).status_code == status


def test_every_skipped_file_is_named(admin_client):
    code = zipped(**{"303_dot_docx": b"PK", "readme_dot_txt": b"Read me", "_dot_DS_Store": b"", "401_dot_pdf": tagged("Section 401. Trucks", TEN)})
    out = ok(import_files(admin_client, ("code.zip", code), ("notes.docx", zipped(document_dot_xml=b"<a/>")), ("old.doc", b"\xd0\xcf"), commit="false"))
    assert out["files_processed"] == 1
    assert out["warnings"] == [
        "code.zip: 2 file(s) skipped (only PDF files can be imported): 303.docx, readme.txt",
        "notes.docx: skipped (only PDF files can be imported)",
        "old.doc: skipped (only PDF files can be imported)",
    ]


def test_a_preview_remembers_that_pages_could_not_be_read(admin_client, monkeypatch):
    from app.modules.codification import import_reading

    read = import_reading.parse_code_pdf
    monkeypatch.setattr(import_reading, "parse_code_pdf", lambda *args, **kw: {**read(*args, **kw), "unread_pages": [2]})
    section, _ = only_section(admin_client, "401.pdf", tagged("Section 401. Trucks", TEN))
    assert section["text_incomplete"] is True
