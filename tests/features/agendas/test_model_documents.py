"""Resolutions and ordinances read as the League of Minnesota Cities model documents do."""

import io

import pytest
from pypdf import PdfReader

from app.dates import passed_date
from app.modules.agendas import migrations
from app.modules.agendas.agenda_pdf import render_legislative_document_pdf
from app.modules.agendas.agenda_pdf.legislative import _paragraph
from app.modules.agendas.schema import _DOCUMENT_TEMPLATES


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


@pytest.mark.parametrize(("body", "read"), [
    ("It snows.", "RESOLUTION NO. 7 SNOW It snows."),
    ("[center]NUMBER 7[/center]\n\nIt snows.", "NUMBER 7 SNOW It snows."),
])
def test_a_template_with_no_title_line_is_given_one_under_the_number(body, read):
    pdf = render_legislative_document_pdf(city_name="Oakridge", doc_kind="resolution", doc_number="7", title="Snow", body=body)
    assert words(pdf).startswith(read)


@pytest.mark.parametrize(("kind", "attested"), [("resolution", "Attested City Clerk:"), ("ordinance", "Attested: City Clerk:")])
def test_the_template_is_the_whole_document_above_the_signature_lines(kind, attested):
    pdf = render_legislative_document_pdf(
        city_name="Oakridge", doc_kind=kind, doc_number="7", title="Snow", meeting_date="2026-12-15",
        body="[center]**NUMBER 7**[/center]\n\n[title]About snow[/title]\n\nIt snows.")
    assert words(pdf) == f"NUMBER 7 ABOUT SNOW It snows. Mayor: {attested} Page 1"


def test_a_generated_ordinance_fills_in_the_models_blanks(admin_client):
    admin_client.put("/api/agendas/preferences", json={"city_name": "Oakridge"})
    agenda = admin_client.post("/api/agendas", json={"title": "M", "body": "City Council", "meeting_date": "2026-12-15"}).json()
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


def test_an_upgrade_rewords_only_templates_the_city_has_not_changed(admin_client):
    from app.db import pool

    first = (
        "[center]**ORDINANCE NO. {{doc_number}}**[/center]\n\n"
        "**An Ordinance Amending Ordinance No. [Insert Ordinance No. here] Adopted on [Insert Date Adopted Here], and Titled “An Ordinance Relating To {{title}}”**\n\n"
        "The City Council of the City of {{city_name}}, Minnesota ordains:\n\n"
        "**Section 1.**\n"
        "Ordinance No. [insert number here] adopted on [insert date adopted here] and titled “An ordinance [insert ordinance title here]” is amended to read:\n\n"
        "**Section 2.**\n"
        "[Repeat the ordinance, section, or subsection as it will read when amended.]\n\n"
        "**Section 3.**\n"
        "This ordinance becomes effective on {{effective_date}} from and after its passage and publication.\n\n"
        "Passed by the City Council of {{city_name}}, Minnesota, this {{meeting_date}}."
    )
    bodies = {name: body for name, _, _, body in _DOCUMENT_TEMPLATES}
    with pool.connection() as conn, conn.transaction():
        conn.execute("UPDATE document_templates SET body_template = %s WHERE name = 'Amending an Existing Ordinance'", (first,))
        conn.execute("UPDATE document_templates SET body_template = 'Ours' WHERE name = 'Standard Ordinance'")
        migrations._use_league_wording(conn)
        now = _bodies(conn)
    assert now["Amending an Existing Ordinance"] == bodies["Amending an Existing Ordinance"]
    assert now["Standard Ordinance"] == "Ours"

    # The same first wording under another name, or in a template that is the city's own, is left alone.
    with pool.connection() as conn, conn.transaction():
        conn.execute("UPDATE document_templates SET body_template = %s WHERE name = 'Standard Ordinance'", (first,))
        conn.execute(
            "UPDATE document_templates SET body_template = %s, is_system = FALSE WHERE name = 'Amending an Existing Ordinance'", (first,))
        migrations._use_league_wording(conn)
        now = _bodies(conn)
    assert now["Standard Ordinance"] == first and now["Amending an Existing Ordinance"] == first
