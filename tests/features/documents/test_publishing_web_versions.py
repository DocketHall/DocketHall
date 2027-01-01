"""Publishing a web version of a stored PDF, and what a review, a repair and an exemption need first."""

import hashlib
import shutil
from datetime import date, timedelta

import pymupdf
import pytest

from app.values.civic_time import is_business_day, is_federal_holiday
from app.pdf.ua import render_pdf_ua
from app.pdf_accessibility import remediate, web_version_routes
from tests.support.payments import ok, sql
from tests.support.questions import agree

CHECKLIST = {"numbers_dates_checked": True, "headings_tables_order_checked": True, "alt_text_checked": True}
REQUESTS = "/api/pdf/public/remediation-requests"


def plain_pdf(text="Water rates for the coming year.") -> bytes:
    doc = pymupdf.open()
    doc.new_page().insert_text((60, 80), text)
    return doc.tobytes()


def scan(text="Water rates for the coming year") -> bytes:
    src = pymupdf.open()
    page = src.new_page()
    page.insert_text((60, 120), text, fontsize=24)
    out = pymupdf.open()
    out.new_page().insert_image(page.rect, stream=page.get_pixmap(dpi=150).tobytes("png"))
    return out.tobytes()


def attach(admin, notice, raw):
    ok(agree(admin, "POST", f"/api/notices/{notice}/attachment", files={"file": ("a.pdf", raw, "application/pdf")}, reason="A test run"))


@pytest.fixture
def notice(admin_client):
    """A published notice with an untagged PDF."""
    number = ok(agree(admin_client, "POST",
        "/api/notices", json={"title": "Water rates", "category": "public_notice", "body": "Rates.", "is_published": True}
    ), 201)["id"]
    attach(admin_client, number, plain_pdf())
    yield number
    sql("DELETE FROM pdf_triage_status WHERE source_type = 'notice' AND source_id = %s", number)
    sql("DELETE FROM accessible_html_companions WHERE source_type = 'notice' AND source_id = %s", number)
    agree(admin_client, "DELETE", f"/api/notices/{number}")


def web_version(notice):
    return f"/api/pdf/companions/notice/{notice}"


def publish(admin, notice, publication="web_only"):
    ok(admin.put(web_version(notice), json={"title": "Water rates", "html_content": "<p>Corrected rates.</p>"}))
    return ok(admin.post(f"{web_version(notice)}/approve", json={**CHECKLIST, "publication": publication}))


def repair(admin, notice):
    return agree(admin, "POST", "/api/pdf/audit/remediate", json={"source_type": "notice", "source_id": notice, "title": "Water rates"})


def exempt(admin, notice, **extra):
    return admin.put(f"/api/pdf/triage/notice/{notice}", json={
        "triage_status": "archived_exempt", "exempt_reason": "Kept for history", "exemption_type": "archived_web", "document_date": "2015-06-01",
        "conditions": {"kept_for_reference": True, "unchanged_since_archiving": True}, **extra,
    })


def blamed(answer):
    assert answer.status_code == 400, answer.text
    return [item["loc"][-1] for item in answer.json()["detail"]]


def audited(admin, notice):
    return next(i for i in ok(admin.get("/api/pdf/audit?module=City%20Notices"))["items"] if i["source_id"] == notice)


def test_saving_a_new_draft_keeps_the_review_notes_unless_it_sends_its_own(admin_client, notice):
    def save(**extra):
        return ok(admin_client.put(web_version(notice), json={"title": "Water rates", "html_content": "<p>Newer rates.</p>", **extra}))

    reviewed = publish(admin_client, notice)["review_notes"]
    assert reviewed
    assert save()["review_notes"] == reviewed
    assert save(review_notes=reviewed)["review_notes"] == reviewed
    assert save(review_notes=[])["review_notes"] == []


def test_each_new_note_is_dated_once(admin_client, notice, monkeypatch):
    def on(day):
        monkeypatch.setattr(web_version_routes, "city_today", lambda conn=None: day)

    def save(*notes):
        body = {"title": "Water rates", "html_content": "<p>Newer rates.</p>", "review_notes": list(notes)}
        return admin_client.put(web_version(notice), json=body)

    on(date(2026, 1, 5))
    assert ok(save("Check the totals"))["review_notes"] == ["5 Jan 2026: Check the totals"]
    on(date(2026, 2, 9))
    long_note = "x" * 500
    approved = ok(admin_client.post(f"{web_version(notice)}/approve", json={**CHECKLIST, "publication": "web_only", "review_note": long_note}))
    kept = approved["review_notes"]
    assert kept[0] == "5 Jan 2026: Check the totals"
    assert kept[1].startswith("9 Feb 2026: Checklist verified")
    assert kept[-1] == f"9 Feb 2026: Reviewer note: {long_note}"

    on(date(2026, 3, 2))
    assert ok(save(*kept, "Ask the clerk"))["review_notes"] == [*kept, "2 Mar 2026: Ask the clerk"]
    assert blamed(save("y" * 501)) == ["review_notes"]

    sql("UPDATE accessible_html_companions SET review_notes = '[\"No date\"]' WHERE source_type = 'notice' AND source_id = %s", notice)
    assert ok(save("No date"))["review_notes"] == ["No date"]

    for _ in range(2):
        notes = ok(admin_client.post(f"{web_version(notice)}/approve", json={**CHECKLIST, "publication": "web_only"}))["review_notes"]
        ok(save(*notes, *[f"Note {n}" for n in range(50 - len(notes))]))
    capped = ok(admin_client.post(f"{web_version(notice)}/approve", json={**CHECKLIST, "publication": "web_only"}))["review_notes"]
    assert len(capped) == 50
    assert capped[-1].startswith("2 Mar 2026: Checklist verified")


# ------------------------------------------------------------------ requests from residents
def test_a_request_needs_a_way_to_reply_but_no_name(anon_client):
    before = sql("SELECT count(*) FROM pdf_remediation_requests")[0]
    refused = anon_client.post(REQUESTS, json={"document_title": "Budget", "requester_name": "Pat", "requester_email": " "})
    assert blamed(refused) == ["requester_email", "requester_phone"]
    assert sql("SELECT count(*) FROM pdf_remediation_requests")[0] == before
    for contact in ({"requester_email": "pat@home.example"}, {"requester_phone": "555-010-0123"}):
        assert ok(anon_client.post(REQUESTS, json={"document_title": "Budget", **contact}))["reply_possible"]


def test_public_pages_link_to_a_request_for_that_document(admin_client, anon_client, notice):
    ok(exempt(admin_client, notice))
    archive = anon_client.get("/api/pdf/public/archive?format=html").text
    link = f"/pages/accessibility-statement?document=Water+rates&amp;document_url=%2Fapi%2Fnotices%2Fpublic%2F{notice}%2Fattachment&amp;source_type=notice&amp;source_id={notice}"
    assert link in archive
    publish(admin_client, notice)
    attach(admin_client, notice, plain_pdf("New rates"))
    updating = anon_client.get(f"/api/pdf/public/companions/notice/{notice}?format=html").text
    assert "being checked again" in updating and link in updating


# ------------------------------------------------------------------ reviews
def test_a_review_needs_a_note_and_a_file_that_passes_and_can_be_undone(admin_client, notice):
    url = f"/api/pdf/reviews/notice/{notice}"
    assert blamed(admin_client.post(url, json={"note": "  "})) == ["note"]
    failing = admin_client.post(url, json={"note": "Looks fine"})
    assert failing.status_code == 409 and "still fails" in failing.json()["detail"]
    assert admin_client.delete(url).status_code == 404

    attach(admin_client, notice, render_pdf_ua("Water rates", "<h2>Rates</h2><p>Enough words to count as text on this page.</p>"))
    ok(admin_client.post(url, json={"note": "Read it with a screen reader"}))
    assert audited(admin_client, notice)["human_review"]["note"] == "Read it with a screen reader"
    ok(agree(admin_client, "DELETE", url))
    assert audited(admin_client, notice)["human_review"] is None


# ------------------------------------------------------------------ approving and unpublishing
def test_an_automatic_conversion_must_be_edited_before_approval(admin_client, notice):
    made = ok(admin_client.get(f"/api/pdf/audit/notice/{notice}/html"))
    sql("UPDATE pdf_conversions SET warnings = '[\"Page 1 was hard to read.\"]' WHERE source_id = %s", notice)
    url = web_version(notice)
    saved = ok(admin_client.put(url, json={"title": "Water rates", "html_content": made["html"], "source_sha256": made["source_sha256"]}))
    assert saved["is_unedited_conversion"] and saved["conversion_warnings"] == ["Page 1 was hard to read."]
    refused = admin_client.post(f"{url}/approve", json={**CHECKLIST, "publication": "web_only"})
    assert refused.status_code == 400 and "automatic conversion" in refused.json()["detail"]

    corrected = made["html"].replace("Water rates", "Water and sewer rates")
    assert corrected != made["html"]
    saved = ok(admin_client.put(url, json={"title": "Water rates", "html_content": corrected}))
    assert not saved["is_unedited_conversion"] and saved["conversion_warnings"] == ["Page 1 was hard to read."]
    assert ok(admin_client.post(f"{url}/approve", json={**CHECKLIST, "publication": "web_only"}))["status"] == "approved"


def test_unpublishing_makes_a_retired_pdf_public_again(admin_client, anon_client, notice):
    url, pdf = web_version(notice), f"/api/notices/public/{notice}/attachment"
    assert admin_client.post(f"{url}/unpublish").status_code == 409
    publish(admin_client, notice)
    assert anon_client.get(pdf, follow_redirects=False).status_code == 303
    draft = ok(admin_client.post(f"{url}/unpublish"))
    assert draft["status"] == "draft" and "Corrected rates" in draft["html_content"]
    assert anon_client.get(pdf, follow_redirects=False).status_code == 200
    assert anon_client.get(f"/api/pdf/public/companions/notice/{notice}").status_code == 404
    assert admin_client.post(f"{url}/unpublish").status_code == 409


# ------------------------------------------------------------------ repairing
def test_a_repair_that_changes_nothing_leaves_the_file_alone(admin_client, notice):
    first = ok(repair(admin_client, notice))
    assert first["changed"] and first["original_kept"] and first["actions_taken"]
    key = sql("SELECT attachment_key FROM city_notices WHERE id = %s", notice)[0]
    publish(admin_client, notice)
    again = ok(admin_client.post("/api/pdf/audit/remediate", json={"source_type": "notice", "source_id": notice, "title": "Water rates"}))
    assert not again["changed"] and not again["original_kept"] and again["object_key"] == key
    assert sql("SELECT attachment_key FROM city_notices WHERE id = %s", notice)[0] == key
    assert ok(admin_client.get(web_version(notice)))["status"] == "approved"


def test_a_repair_that_withdraws_something_asks_first_and_says_so(admin_client, notice):
    publish(admin_client, notice)
    ok(exempt(admin_client, notice))
    asked = admin_client.post("/api/pdf/audit/remediate", json={"source_type": "notice", "source_id": notice, "title": "Water rates"})
    assert asked.status_code == 409
    assert "web version goes offline" in asked.json()["detail"] and "exemption is removed" in asked.json()["detail"]
    assert ok(admin_client.get(web_version(notice)))["status"] == "approved"

    done = ok(repair(admin_client, notice))
    assert done["changed"] and done["web_version_withdrawn"] and done["exemption_revoked"]
    assert audited(admin_client, notice)["triage_status"] == "active"

    # The text is the same, so the web version can be saved for the repaired file and approved again
    stale = ok(admin_client.get(web_version(notice)))
    assert stale["status"] == "stale" and stale["repaired_source_sha256"]
    body = {"title": stale["title"], "html_content": stale["html_content"], "source_sha256": stale["repaired_source_sha256"]}
    assert ok(admin_client.put(web_version(notice), json=body))["status"] == "draft"
    ok(admin_client.post(f"{web_version(notice)}/approve", json={**CHECKLIST, "publication": "web_only"}))


def test_a_replaced_file_is_not_taken_for_a_repair(admin_client, notice):
    publish(admin_client, notice)
    attach(admin_client, notice, plain_pdf("Different rates"))
    assert ok(admin_client.get(web_version(notice)))["repaired_source_sha256"] == ""


@pytest.mark.skipif(not shutil.which("tesseract"), reason="tesseract binary not installed")
def test_a_repaired_scan_is_still_treated_as_a_scan(admin_client, notice):
    attach(admin_client, notice, scan())
    assert ok(repair(admin_client, notice))["changed"]
    made = ok(admin_client.get(f"/api/pdf/audit/notice/{notice}/html"))
    assert made["used_ocr"]
    # A caller that says nothing about OCR does not hide it
    saved = ok(admin_client.put(web_version(notice), json={"title": "Water rates", "html_content": "<p>Rates.</p>", "used_ocr": False}))
    assert saved["used_ocr"] and [gap["id"] for gap in saved["gaps"]] == ["page-1"]


def test_every_word_ocr_was_unsure_of_is_named(monkeypatch):
    words = [f"word{n}" for n in range(12)]
    found = {"pages_text": ["Rates"], "warnings": ["OCR was not sure"], "used_ocr": True, "unsure_words": {1: [*words, "word0"]}}
    monkeypatch.setattr(remediate, "extract_pdf_document", lambda *_, **__: found)
    warning = next(w for w in remediate.pdf_to_accessible_html(plain_pdf())["warnings"] if w.startswith("Page 1:"))
    assert warning.endswith(f"{', '.join(words)}.")


def test_replacing_a_file_forgets_the_kept_original(admin_client, notice):
    original = plain_pdf("The first file")
    attach(admin_client, notice, original)
    ok(repair(admin_client, notice))
    url = f"/api/pdf/audit/notice/{notice}/original"
    assert admin_client.get(url).content == original
    attach(admin_client, notice, plain_pdf("The second file"))
    assert admin_client.get(url).status_code == 404
    assert sql("SELECT count(*) FROM pdf_original_versions WHERE source_type = 'notice' AND source_id = %s", notice)[0] == 0


# ------------------------------------------------------------------ exemptions
def test_a_preexisting_document_must_have_been_posted_in_time(admin_client, notice):
    preexisting = {
        "exemption_type": "preexisting_document",
        "conditions": {"posted_before_compliance_date": True, "not_used_and_not_instructions": True},
    }
    sql("UPDATE city_notices SET created_at = '2030-01-02 12:00+00', attachment_stored_at = NULL WHERE id = %s", notice)
    refused = exempt(admin_client, notice, **preexisting)
    assert refused.status_code == 400 and "added or replaced here on 2 Jan 2030" in refused.json()["detail"]
    sql("UPDATE city_notices SET created_at = '2020-01-02 12:00+00' WHERE id = %s", notice)
    ok(exempt(admin_client, notice, **preexisting))


def test_a_file_replaced_after_the_compliance_date_is_not_preexisting(admin_client, notice):
    sql("UPDATE city_notices SET created_at = '2020-01-02 12:00+00' WHERE id = %s", notice)
    attach(admin_client, notice, plain_pdf("A later file"))
    stored_on = sql("SELECT attachment_stored_at::date FROM city_notices WHERE id = %s", notice)[0]
    # The compliance date is moved back, so that the upload just made counts as late.
    sql("UPDATE pdf_accessibility_settings SET compliance_date = %s WHERE id = 1", stored_on - timedelta(days=1))
    refused = exempt(
        admin_client, notice, exemption_type="preexisting_document",
        conditions={"posted_before_compliance_date": True, "not_used_and_not_instructions": True},
    )
    assert refused.status_code == 400 and "not replaced on or after" in refused.json()["detail"]


def test_a_new_scan_of_old_paper_is_archived_and_found_only_there(admin_client, anon_client, notice):
    sql("UPDATE city_notices SET created_at = '2030-01-02 12:00+00' WHERE id = %s", notice)
    ok(exempt(admin_client, notice))
    entry = f"/api/pdf/public/archive?format=html&document=notice:{notice}"
    listed = ok(anon_client.get("/api/pdf/public/companions?source_type=notice"))
    assert listed["archived"] == [{"source_type": "notice", "source_id": notice, "url": entry}]
    moved = anon_client.get(f"/api/notices/public/{notice}/attachment", follow_redirects=False)
    assert (moved.status_code, moved.headers["location"]) == (303, entry)
    page = anon_client.get(entry).text
    assert "<h2>Archived documents</h2>" in page and "Older documents posted" not in page


def test_a_refused_exemption_names_the_fields(admin_client, notice):
    assert blamed(exempt(admin_client, notice, exempt_reason="short")) == ["exempt_reason"]
    assert blamed(exempt(admin_client, notice, document_date="")) == ["document_date"]
    assert blamed(exempt(admin_client, notice, document_date="2029-01-01")) == ["document_date"]
    assert blamed(exempt(admin_client, notice, conditions={"kept_for_reference": True})) == ["unchanged_since_archiving"]


# ------------------------------------------------------------------ the list and the calendar
def test_an_empty_list_has_no_score(admin_client, notice):
    answer = ok(admin_client.get("/api/pdf/audit?module=City%20Notices&triage=companion_approved"))
    assert answer["items"] == [] and answer["summary"]["average_score"] is None


def test_the_kept_hash_is_that_of_the_repaired_file(admin_client, notice):
    ok(repair(admin_client, notice))
    stored = admin_client.get(f"/api/pdf/audit/notice/{notice}/file").content
    assert sql("SELECT repaired_sha256 FROM pdf_original_versions WHERE source_id = %s", notice)[0] == hashlib.sha256(stored).hexdigest()


@pytest.mark.parametrize("day", ["2026-01-01", "2026-01-19", "2026-02-16", "2026-05-25", "2026-06-19", "2026-07-03", "2026-09-07",
                                 "2026-10-12", "2026-11-11", "2026-11-26", "2026-12-25", "2027-07-05", "2021-12-31", "2027-12-24"])
def test_federal_holidays_are_not_business_days(day):
    assert is_federal_holiday(date.fromisoformat(day)) and not is_business_day(date.fromisoformat(day))


@pytest.mark.parametrize("day", ["2026-05-18", "2026-11-19", "2026-12-24", "2026-07-06", "2026-01-12"])
def test_ordinary_weekdays_are_business_days(day):
    assert is_business_day(date.fromisoformat(day))


def test_a_file_shows_its_own_web_version(api_client):
    from app.db import pool
    from app.pdf_accessibility.web_version_queries import published_version

    with pool.connection() as conn:
        for source_id in (1, 2):
            conn.execute("INSERT INTO accessible_html_companions (source_type, source_id, title, html_content, status) "
                         "VALUES ('notice', %s, %s, '<p>', 'approved')", (source_id, f"Notice {source_id}"))
        assert published_version(conn, "notice", 2)["title"] == "Notice 2"
        assert published_version(conn, "notice", 3) is None


def test_the_notes_on_a_web_version_are_those_of_its_own_file(api_client):
    from app.db import pool
    from app.pdf_accessibility.web_version_queries import review_notes

    sql("INSERT INTO accessible_html_companions (source_type, source_id, html_content) VALUES ('notice', 2, '')")
    for number in (1, 2):
        sql("INSERT INTO accessible_html_companions (source_type, source_id, html_content, review_notes) "
            "VALUES ('record', %s, '', to_jsonb(ARRAY[%s]))", number, f"Note {number}")
    with pool.connection() as conn:
        assert [review_notes(conn, "record", number) for number in (1, 2, 3)] == [["Note 1"], ["Note 2"], []]


def test_only_archived_web_content_is_listed_as_archived(api_client):
    from app.db import pool
    from app.pdf_accessibility.queries import archived_files

    files = (("archived_exempt", "archived_web"), ("archived_exempt", "preexisting_document"), ("active", "archived_web"))
    for number, (status, exemption) in enumerate(files, start=1):
        sql("INSERT INTO pdf_triage_status (source_type, source_id, triage_status, exemption_type) VALUES ('record', %s, %s, %s)", number, status, exemption)
    with pool.connection() as conn:
        assert [row["source_id"] for row in archived_files(conn, [])] == [1]
