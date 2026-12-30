"""Links in the agenda packet and the City Code PDFs open the right file for the public, and only for the public."""

import io

import pymupdf
import pytest

from app.storage import document_bucket, document_storage
from tests.support.agendas import finalize, make_agenda, patch_agenda
from tests.support.payments import ok, sql, uid
from tests.support.questions import agree

SITE = "https://city.example.com"
CHECKLIST = {"numbers_dates_checked": True, "headings_tables_order_checked": True, "alt_text_checked": True}


@pytest.fixture
def site(admin_client, monkeypatch):
    monkeypatch.setenv("APP_BASE_URL", SITE)


def pdf(text, pages=1) -> bytes:
    doc = pymupdf.open()
    for number in range(pages):
        doc.new_page().insert_text((60, 80), f"{text} {number}")
    return doc.tobytes()


def links(raw):
    """Each link annotation that leaves the PDF, as its address and the text it covers."""
    return [
        (link["uri"], " ".join(page.get_textbox(link["from"]).split()))
        for page in pymupdf.open(stream=raw, filetype="pdf") for link in page.get_links() if link.get("uri")
    ]


def words(raw):
    return "".join(page.get_text() for page in pymupdf.open(stream=raw, filetype="pdf"))


def fetch(client, address):
    assert address.startswith(f"{SITE}/")
    return client.get(address.removeprefix(SITE), headers={"Accept": "text/html"})


def attach(admin, agenda, title, raw):
    url = f"/api/agendas/{agenda['id']}/items/{agenda['items'][0]['id']}/documents"
    ok(agree(admin, "POST", url, files={"file": (f"{title.lower()}.pdf", raw, "application/pdf")},
                  data={"title": title}, reason="A test run"), 201)
    return sql("SELECT max(id) FROM agenda_documents")[0]


@pytest.fixture
def meeting(admin_client, site):
    """A published agenda with two PDF attachments."""
    agenda = make_agenda(admin_client, "Roads")
    files = {"Budget": pdf("Budget", 3), "Map": pdf("Map")}
    ids = {title: attach(admin_client, agenda, title, raw) for title, raw in files.items()}
    finalize(admin_client, agenda["id"])
    return agenda, files, ids


def public_packet(client, agenda):
    res = client.get(f"/api/agendas/public/{agenda['id']}/packet.pdf")
    assert res.status_code == 200, res.text
    return res.content


def file_address(agenda, doc_id):
    return f"{SITE}/api/agendas/public/{agenda['id']}/documents/{doc_id}/file"


def web_version(admin, doc_id, publication="alongside"):
    url = f"/api/pdf/companions/agenda_document/{doc_id}"
    ok(admin.put(url, json={"title": "Budget", "html_content": "<p>Budget in words.</p>"}))
    return admin.post(f"{url}/approve", json={**CHECKLIST, "publication": publication, "keep_pdf_reason": "The drawings must stay"})


# ------------------------------------------------------------------ the packet
def test_each_packet_link_names_its_file_and_pages_and_opens_it(meeting, anon_client):
    agenda, files, ids = meeting
    found = links(public_packet(anon_client, agenda))
    for title, kind in (("Budget", "PDF, 3 pages"), ("Map", "PDF, 1 page")):
        address = file_address(agenda, ids[title])
        assert f"Open {title} ({kind})" in [text for uri, text in found if uri == address]
        res = fetch(anon_client, address)
        assert res.status_code == 200 and res.content == files[title]
        assert res.headers["content-type"] == "application/pdf"


def test_the_web_version_link_opens_that_page(meeting, admin_client, anon_client):
    agenda, _files, ids = meeting
    ok(web_version(admin_client, ids["Budget"]))
    found = links(public_packet(anon_client, agenda))
    address = f"{SITE}/api/pdf/public/companions/agenda_document/{ids['Budget']}"
    assert "Read the accessible web version of Budget" in [text for uri, text in found if uri == address]
    page = fetch(anon_client, address)
    assert page.status_code == 200 and "Budget in words." in page.text


def test_an_attachment_cannot_be_replaced_by_a_web_page_so_its_link_keeps_working(meeting, admin_client, anon_client):
    agenda, files, ids = meeting
    assert web_version(admin_client, ids["Budget"], publication="web_only").status_code == 400
    assert fetch(anon_client, file_address(agenda, ids["Budget"])).content == files["Budget"]


@pytest.mark.parametrize("state", ["reopened", "uploaded packet", "agendas hidden"])
def test_links_in_a_saved_packet_stop_working_when_the_public_may_not_see_them(meeting, admin_client, anon_client, state):
    agenda, _files, ids = meeting
    ok(web_version(admin_client, ids["Budget"]))
    saved = [uri for uri, _text in links(public_packet(anon_client, agenda))]
    assert len(set(saved)) == 3
    if state == "reopened":
        patch_agenda(admin_client, agenda["id"], status="In-Progress Agendas")
    elif state == "uploaded packet":
        ok(agree(admin_client, "POST", f"/api/agendas/{agenda['id']}/packet-pdf", reason="A test run",
                             files={"file": ("a.pdf", pdf("Whole packet"), "application/pdf")}))
    else:
        sql("UPDATE site_settings SET home_hidden_cards = '[\"agendas\"]'")
    for address in saved:
        if state == "uploaded packet" and "/companions/" in address:
            continue  # The web version belongs to the attachment, and goes when its file link does.
        assert fetch(anon_client, address).status_code == 404, address
    if state == "uploaded packet":
        web = next(a for a in saved if "/companions/" in a)
        assert fetch(anon_client, web).status_code == 404


def test_a_replaced_attachment_gets_a_new_link_and_the_old_one_stops(meeting, admin_client, anon_client):
    agenda, _files, ids = meeting
    patch_agenda(admin_client, agenda["id"], status="In-Progress Agendas")
    ok(agree(admin_client, "DELETE", f"/api/agendas/{agenda['id']}/items/{agenda['items'][0]['id']}/documents/{ids['Budget']}"))
    newer = pdf("Revised budget", 2)
    new_id = attach(admin_client, agenda, "Revised budget", newer)
    finalize(admin_client, agenda["id"])
    found = links(public_packet(anon_client, agenda))
    assert file_address(agenda, ids["Budget"]) not in [uri for uri, _text in found]
    assert (file_address(agenda, new_id), "Open Revised budget (PDF, 2 pages)") in found
    assert fetch(anon_client, file_address(agenda, new_id)).content == newer
    assert fetch(anon_client, file_address(agenda, ids["Budget"])).status_code == 404


def test_a_packet_of_an_unpublished_agenda_has_links_the_public_cannot_open(admin_client, anon_client, site):
    agenda = make_agenda(admin_client, "Roads")
    attach(admin_client, agenda, "Budget", pdf("Budget"))
    staff = admin_client.get(f"/api/agendas/{agenda['id']}/packet.pdf")
    assert staff.status_code == 200
    (address,) = {uri for uri, _text in links(staff.content)}
    assert anon_client.get(f"/api/agendas/public/{agenda['id']}/packet.pdf").status_code == 403
    assert fetch(anon_client, address).status_code == 404


def test_without_a_city_address_both_paths_are_printed_and_nothing_is_linked(admin_client, anon_client, monkeypatch):
    monkeypatch.setenv("APP_BASE_URL", "")
    agenda = make_agenda(admin_client, "Roads")
    doc_id = attach(admin_client, agenda, "Budget", pdf("Budget"))
    finalize(admin_client, agenda["id"])
    ok(web_version(admin_client, doc_id))
    raw = public_packet(anon_client, agenda)
    assert links(raw) == []
    printed = "".join(words(raw).split())
    assert f"/api/agendas/public/{agenda['id']}/documents/{doc_id}/file" in printed
    assert f"/api/pdf/public/companions/agenda_document/{doc_id}" in printed


# ------------------------------------------------------------------ the City Code
def section(admin, chapter, number, title, parent=None, published=True, raw=None):
    made = ok(agree(admin, "POST", "/api/codification/sections", json={
        "chapter_id": chapter, "parent_id": parent, "section_number": number, "title": title}), 201)["id"]
    sql("UPDATE code_sections SET is_published = %s WHERE id = %s", published, made)
    if raw:
        key = f"code/{uid()}.pdf"
        document_storage().put_object(document_bucket(), key, io.BytesIO(raw), length=len(raw), content_type="application/pdf")
        sql("UPDATE code_sections SET object_key = %s WHERE id = %s", key, made)
    return made


@pytest.fixture
def code(admin_client, site):
    """A published section with subsections that exist only as PDFs, one of them a draft."""
    chapter = ok(admin_client.post("/api/codification/chapters", json={"code_prefix": uid(), "title": "Zoning", "is_published": True}), 201)["id"]
    top = section(admin_client, chapter, "1-1", "Setbacks")
    files = {"Figures": pdf("Figures", 2), "Draft figures": pdf("Draft figures")}
    shown = section(admin_client, chapter, "1-1-1", "Figures", parent=top, raw=files["Figures"])
    hidden = section(admin_client, chapter, "1-1-2", "Draft figures", parent=top, published=False, raw=files["Draft figures"])
    return {"chapter": chapter, "top": top, "shown": shown, "hidden": hidden, "files": files}


def section_address(number):
    return f"{SITE}/api/codification/sections/{number}/pdf"


@pytest.mark.parametrize("path", ["public/full.pdf", "sections/{top}/pdf"])
def test_code_pdfs_link_each_published_pdf_section_with_its_pages(code, anon_client, path):
    res = anon_client.get(f"/api/codification/{path.format(**code)}")
    assert res.status_code == 200, res.text
    found = [(uri, text) for uri, text in links(res.content) if uri == section_address(code["shown"])]
    assert "Open Sec. 1-1-1 — Figures (PDF, 2 pages)" in [text for _uri, text in found]
    assert section_address(code["hidden"]) not in [uri for uri, _text in links(res.content)]
    opened = fetch(anon_client, section_address(code["shown"]))
    assert opened.status_code == 200 and opened.content == code["files"]["Figures"]
    assert fetch(anon_client, section_address(code["hidden"])).status_code == 404


def test_a_saved_code_link_stops_working_when_the_chapter_is_unpublished(code, admin_client, anon_client):
    ok(admin_client.patch(f"/api/codification/chapters/{code['chapter']}", json={"is_published": False}))
    assert fetch(anon_client, section_address(code["shown"])).status_code == 404


def test_a_section_pdf_without_a_city_address_prints_the_path(code, anon_client, monkeypatch):
    monkeypatch.setenv("APP_BASE_URL", "")
    raw = anon_client.get(f"/api/codification/sections/{code['top']}/pdf").content
    assert links(raw) == []
    assert f"/api/codification/sections/{code['shown']}/pdf" in "".join(words(raw).split())


def test_headings_of_a_web_version_go_under_the_attachments_own_and_skip_no_level():
    import re

    from app.modules.agendas.agenda_pdf.packet_attachments import _inline_companion_html

    made = _inline_companion_html("<h1>Plan</h1><h2>Streets</h2><h3>Oak</h3><h4>North side</h4><h1>Costs</h1><h4>Paving</h4>")
    assert re.findall(r"<h(\d)>([^<]+)</h(\d)>", made) == [
        ("4", "Plan", "4"), ("5", "Streets", "5"), ("6", "Oak", "6"), ("6", "North side", "6"), ("4", "Costs", "4"), ("5", "Paving", "5")]
