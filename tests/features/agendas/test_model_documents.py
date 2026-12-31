"""Resolutions and ordinances read as the League of Minnesota Cities model documents do."""

import io

import pytest
from pypdf import PdfReader

from app.values.dates import passed_date
from app.modules.agendas.agenda_pdf import render_legislative_document_pdf
from app.modules.agendas.agenda_pdf.legislative import _paragraph, render_model_body_html
from tests.support.questions import agree


def words(pdf: bytes) -> str:
    return " ".join(" ".join(page.extract_text() for page in PdfReader(io.BytesIO(pdf)).pages).split())


@pytest.mark.parametrize(("day", "words"), [
    ("2026-12-01", "1st day of December, 2026"), ("2026-12-02", "2nd day of December, 2026"),
    ("2026-12-03", "3rd day of December, 2026"), ("2026-12-04", "4th day of December, 2026"),
    ("2026-12-11", "11th day of December, 2026"), ("2026-12-13", "13th day of December, 2026"),
    ("2026-12-14", "14th day of December, 2026"), ("2026-12-22", "22nd day of December, 2026"),
    ("", "[insert day here] day of [insert month here], [insert year here]"),
])
def test_the_day_of_passage_is_written_as_the_models_write_it(day, words):
    assert passed_date(day) == words


def test_each_kind_of_paragraph_is_set_as_the_model_sets_it():
    assert _paragraph("[center]**ORDINANCE NO. 7**[/center]") == '<p class="number"><strong>ORDINANCE NO. 7</strong></p>'
    assert _paragraph("[title]A Resolution [insert topic][/title]") == (
        '<h1>A Resolution <span class="blank">[insert topic]</span></h1>')
    assert _paragraph("[title-left]**An Ordinance**[/title-left]") == '<h1 style="text-align:left">An Ordinance</h1>'
    assert _paragraph("**Section 1.**") == "<h2>Section 1.</h2>"
    assert _paragraph("[indent]Alternate <1>.") == '<p class="indent">Alternate &lt;1&gt;.</p>'
    assert _paragraph("Passed by the Council.") == '<p class="passed">Passed by the Council.</p>'
    assert _paragraph("Plain.") == "<p>Plain.</p>"
    assert _paragraph("- salt\n- sand") == "<ul><li>salt</li><li>sand</li></ul>"


@pytest.mark.parametrize(("body", "heading"), [
    ("[center]**NO. 7**[/center]\n\n[title]About snow[/title]", '<h4><span class="number">NO. 7</span> About snow</h4>'),
    ("[center]**NO. 7**[/center]\n\n[title-left]About snow[/title-left]",
     '<h4 style="text-align:left"><span class="number">NO. 7</span> About snow</h4>'),
    ("[center]OAKRIDGE[/center]\n\n[center]NO. 7[/center]\n\n[title]About snow[/title]",
     '<h4><span class="number">OAKRIDGE</span> <span class="number">NO. 7</span> About snow</h4>'),
    ("It snows.", '<h4><span class="number">RESOLUTION NO. 7</span> Snow</h4>'),
    ("[center]NO. 7[/center]\n\nIt snows.\n\n[title]About snow[/title]", '<p class="number">NO. 7</p>'),
])
def test_the_number_and_the_title_are_one_heading(body, heading):
    html = render_model_body_html(
        number_line="RESOLUTION NO. 7", title="Snow", body=body, signatory_primary="Mayor", signatory_secondary="City Clerk",
        attested="Attested", heading_level=4)
    assert html.split("\n")[0] == heading


@pytest.mark.parametrize(("body", "read"), [
    ("It snows.", "RESOLUTION NO. 7 SNOW It snows."),
    ("[center]NUMBER 7[/center]\n\nIt snows.", "NUMBER 7 SNOW It snows."),
])
def test_a_template_with_no_title_line_is_given_one_under_the_number(body, read):
    pdf = render_legislative_document_pdf(city_name="Oakridge", doc_kind="resolution", doc_number="7", title="Snow", body=body)
    assert words(pdf).startswith(read)


@pytest.mark.parametrize(("kind", "attested"), [("resolution", "Attested City Clerk (signature):"), ("ordinance", "Attested: City Clerk (signature):")])
def test_the_template_is_the_whole_document_above_the_signature_lines(kind, attested):
    pdf = render_legislative_document_pdf(
        city_name="Oakridge", doc_kind=kind, doc_number="7", title="Snow", meeting_date="2026-12-15",
        body="[center]**NUMBER 7**[/center]\n\n[title]About snow[/title]\n\nIt snows.")
    assert words(pdf) == f"NUMBER 7 ABOUT SNOW It snows. Mayor (signature): {attested} Page 1"


def test_a_generated_ordinance_fills_in_the_models_blanks(admin_client):
    admin_client.put("/api/agendas/preferences", json={"city_name": "Oakridge"})
    agenda = agree(admin_client, "POST","/api/agendas", json={"title": "M", "body": "City Council", "meeting_date": "2026-12-15"}).json()
    item = admin_client.post(f"/api/agendas/{agenda['id']}/items", json={"title": "Snow", "section": "New Business"}).json()["items"][-1]
    url = f"/api/agendas/{agenda['id']}"

    def generate(effective):
        made = admin_client.post(f"{url}/items/{item['id']}/generate-document", json={
            "doc_kind": "ordinance", "title": "Snow", "effective_date": effective,
            "body": "Effective {{effective_clause}}.\n\nPassed this {{passed_date}} in {{city_name_caps}}."})
        assert made.status_code == 201, made.text
        newest = max(next(i for i in made.json()["items"] if i["id"] == item["id"])["documents"], key=lambda d: d["id"])
        return words(admin_client.get(f"{url}/documents/{newest['id']}/download").content)

    text = generate("")
    assert "Effective from and after its passage and publication." in text
    assert "Passed this 15th day of December, 2026 in OAKRIDGE." in text
    assert "Effective on " in generate("2027-01-01")


def _bodies(conn) -> dict[str, str]:
    return {r["name"]: r["body_template"] for r in conn.execute("SELECT name, body_template FROM document_templates").fetchall()}
