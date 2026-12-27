"""A web version is approved only after a change that a reader would notice, with nothing left unfinished."""

import pymupdf
import pytest

from app.pdf_accessibility.safe_html import reading_content
from tests.features.documents.test_publishing_web_versions import CHECKLIST, attach, blamed, notice, web_version  # noqa: F401
from tests.support.payments import ok

APPROVE = {**CHECKLIST, "publication": "web_only"}


def converted(admin, number):
    return ok(admin.get(f"/api/pdf/audit/notice/{number}/html"))["html"]


def save(admin, number, content, **extra):
    return admin.put(web_version(number), json={"title": "Water rates", "html_content": content, **extra})


def approve(admin, number):
    return admin.post(f"{web_version(number)}/approve", json=APPROVE)


@pytest.mark.parametrize("change", [
    lambda h: h.replace(" ", "  "),
    lambda h: h.replace("\n", "\n\n\t"),
    lambda h: h + "<!-- checked -->",
    lambda h: h.replace("<p>", '<p class="checked">'),
    lambda h: h.replace("<p>", '<p aria-label="checked">'),
    lambda h: h.replace("<p>", '<p data-checked="yes" style="color:red">'),
    lambda h: h + "<p></p><p> &nbsp; </p><span></span><br><hr>",
    lambda h: f"<div><section>{h}</section></div>",
    lambda h: h.replace("rates", "ra<span></span>tes"),
    lambda h: h.replace("rates", "ra&#8203;tes"),
])
def test_a_change_nobody_can_notice_does_not_count_as_an_edit(admin_client, notice, change):  # noqa: F811
    made = converted(admin_client, notice)
    changed = change(made)
    assert changed != made
    assert ok(save(admin_client, notice, changed))["is_unedited_conversion"]
    refused = approve(admin_client, notice)
    assert refused.status_code == 400 and "automatic conversion" in refused.json()["detail"]


@pytest.mark.parametrize(("before", "after"), [
    ("<p>Rates</p>", "<p>Fees</p>"),
    ("<p>Rates</p>", "<h2>Rates</h2>"),
    ("<p>Rates due</p>", "<p>Ratesdue</p>"),
    ('<p><a href="https://a.example">Rates</a></p>', '<p><a href="https://b.example">Rates</a></p>'),
    ("<table><tr><td>Rates</td></tr></table>", "<table><tr><th>Rates</th></tr></table>"),
    ("<p>Rates</p>", '<p><span lang="es">Rates</span></p>'),
    ("<ul><li>one two</li></ul>", "<ul><li>one</li><li>two</li></ul>"),
])
def test_a_change_to_words_or_structure_is_an_edit(before, after):
    assert reading_content(before) != reading_content(after)


@pytest.mark.parametrize("leftover", [
    "<figure><figcaption>Image not copied: no description</figcaption></figure>",
    "<p><em>The text on this page could not be read.</em></p>",
])
def test_text_the_conversion_could_not_carry_over_must_be_replaced(admin_client, notice, leftover):  # noqa: F811
    ok(save(admin_client, notice, f"<p>Corrected rates.</p>{leftover}"))
    refused = approve(admin_client, notice)
    assert refused.status_code == 400 and "still says" in refused.json()["detail"]


def test_a_web_version_needs_a_title(admin_client, notice):  # noqa: F811
    ok(save(admin_client, notice, "<p>Corrected rates.</p>", title=" "))
    refused = approve(admin_client, notice)
    assert refused.status_code == 400 and "no title" in refused.json()["detail"]


@pytest.mark.parametrize("content", ["<p> </p>", "<br>", "<div><span>&nbsp;</span></div>"])
def test_a_page_with_nothing_to_read_is_not_saved(admin_client, notice, content):  # noqa: F811
    assert save(admin_client, notice, content).status_code == 400


def test_the_language_must_be_one_a_screen_reader_knows(admin_client, notice):  # noqa: F811
    for wrong in ("English", "e", "en US", "  "):
        refused = save(admin_client, notice, "<p>Rates.</p>", language=wrong)
        assert (refused.status_code in (400, 422), refused.json()["detail"][0]["loc"]) == (True, ["body", "language"]), wrong
    assert ok(save(admin_client, notice, "<p>Rates.</p>", language="es_MX"))["language"] == "es-MX"


def test_an_empty_header_cell_is_not_a_header(admin_client, notice):  # noqa: F811
    table = "<table><tr><th> </th><th></th></tr><tr><td>Deck</td><td>$5</td></tr></table>"
    ok(save(admin_client, notice, table))
    refused = approve(admin_client, notice)
    assert refused.status_code == 400 and "header cells" in refused.json()["detail"]
    ok(save(admin_client, notice, table.replace("<th></th>", "<th>Fee</th>")))
    ok(approve(admin_client, notice))


def test_a_long_document_must_be_confirmed_as_compared_by_hand(admin_client, notice):  # noqa: F811
    attach(admin_client, notice, long_pdf(501))
    saved = ok(save(admin_client, notice, "<p>Corrected rates.</p>"))
    assert [gap["id"] for gap in saved["gaps"]] == ["too-long"] and "by hand" in saved["gaps"][0]["message"]
    for confirmed in ([], ["page-1"], ["too-long "], ["TOO-LONG"]):
        refused = admin_client.post(f"{web_version(notice)}/approve", json={**APPROVE, "resolved_gaps": confirmed})
        assert refused.status_code == 400 and "by hand" in refused.json()["detail"], confirmed
    ok(admin_client.post(f"{web_version(notice)}/approve", json={**APPROVE, "resolved_gaps": ["too-long"]}))


def long_pdf(pages):
    doc = pymupdf.open()
    for _ in range(pages):
        doc.new_page()
    return doc.tobytes()
