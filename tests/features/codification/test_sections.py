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

"""Sections."""

from __future__ import annotations

import io
import json
import unittest
import uuid
import zipfile
from contextlib import contextmanager
from unittest.mock import MagicMock, patch

import pymupdf
import pytest
from app.messages import webhook_delivery
from app.modules.codification import (
    bulk_import,
    bulk_workers,
    code_pdfs,
    import_reading,
    import_saving,
    section_text,
    services,
    url_discovery,
)
from app.modules.codification import routes as codif_routes
from app.db import pool
from fastapi import HTTPException
from tests.support.pdf_files import small_pdf
from tests.support.rows import row
from tests.support.payments import ok
from tests.support.questions import agree, question
from tests.support.two_editors import opened


@pytest.fixture
def chapter(admin_client):
    prefix = f"T{uuid.uuid4().hex[:6]}"
    res = admin_client.post("/api/codification/chapters", json={"code_prefix": prefix, "title": "Test chapter"})
    assert res.status_code == 201, res.text
    yield res.json()
    admin_client.delete(f"/api/codification/chapters/{res.json()['id']}")

@pytest.fixture
def notices(monkeypatch):
    sent: list[str] = []
    monkeypatch.setattr(services, "notify_topic_subscribers", lambda topic, subject, body, **kw: sent.append(subject))
    return sent

def add_section(client, chapter, number, **fields):
    res = agree(
        client, "POST", "/api/codification/sections",
        json={"chapter_id": chapter["id"], "section_number": number, "title": f"Title {number}", **fields},
    )
    assert res.status_code == 201, res.text
    return res.json()

def revision_count(section_id):
    with pool.connection() as conn:
        return conn.execute("SELECT COUNT(*) FROM code_revisions WHERE section_id = %s", (section_id,)).fetchone()[0]

def db_section(section_id):
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT section_number, title, body, object_key, updated_at FROM code_sections WHERE id = %s", (section_id,)
        ).fetchone()
    return dict(zip(("section_number", "title", "body", "object_key", "updated_at"), row, strict=True)) if row else None

REASON = "Test upload of an untagged file"

def make_pdf(*pages: str) -> bytes:
    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        page.insert_textbox(pymupdf.Rect(50, 50, 560, 780), text, fontsize=11)
    return doc.tobytes()

def section_pdf(label: str) -> bytes:
    return make_pdf(f"This ordinance concerns {label}. It applies to every property inside the city limits at all times.")

def upload(client, section_id, pdf, **form):
    res = agree(
        client, "POST",
        f"/api/codification/sections/{section_id}/pdf",
        files={"file": ("section.pdf", pdf, "application/pdf")},
        data={**{k: str(v).lower() for k, v in form.items()}}, reason=REASON,
    )
    assert res.status_code == 200, res.text
    return res.json()

def db_chapter_sections(chapter):
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT section_number, body, object_key, id FROM code_sections WHERE chapter_id = %s", (chapter["id"],)
        ).fetchall()
    return {r[0]: {"body": r[1], "object_key": r[2], "id": r[3]} for r in rows}

def stored_bytes(key):
    obj = import_saving.document_storage().get_object(import_saving.document_bucket(), key)
    try:
        return obj.read()
    finally:
        obj.close()
        obj.release_conn()

def do_import(client, chapter, files, tree=None, **form):
    parts = [("files", (name, data, "application/octet-stream")) for name, data in files]
    if tree is not None:
        parts.append(("override_tree", ("tree.json", json.dumps(tree).encode(), "application/json")))
    data = {"target_chapter_id": str(chapter["id"]), "commit": "true", "failing_pdfs_reason": REASON, **{k: str(v).lower() for k, v in form.items()}}
    res = agree(client, "POST", "/api/codification/import-pdfs", files=parts, data=data)
    assert res.status_code == 200, res.text
    return res.json()

# ------------------------------------------------------------------ importing without publishing
def import_tree(client, chapter, sections, **fields):
    res = agree(
        client, "POST", "/api/codification/import-tree",
        json={
            "chapters": [{"code_prefix": chapter["code_prefix"], "title": "Test chapter", "sections": sections}],
            "target_chapter_id": chapter["id"],
            "overwrite_existing": True,
            **fields,
        },
    )
    assert res.status_code == 200, res.text
    return res.json()

class _FakeResult:
    def __init__(self, rows=None):
        self._rows = list(rows or [])

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)

class _FakeConn:
    def __init__(self, responses=None):
        self._responses = list(responses or [])
        self.executed = []

    def execute(self, query, params=None):
        self.executed.append((str(query), params))
        if self._responses:
            return _FakeResult(self._responses.pop(0))
        return _FakeResult([])

    @contextmanager
    def transaction(self):
        yield

class _FakeResult_2:
    def __init__(self, rows=None, rowcount=0):
        self._rows = list(rows or [])
        self.rowcount = rowcount

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)

class _FakeConn_2:
    def __init__(self, responses=None):
        self._responses = list(responses or [])
        self.executed = []

    def execute(self, query, params=None):
        self.executed.append((str(query), params))
        if self._responses:
            return _FakeResult_2(self._responses.pop(0), rowcount=1)
        return _FakeResult_2([], rowcount=1)

    @contextmanager
    def transaction(self):
        yield


def test_codification_duplicate_returns_409(admin_client):
    prefix = f"9{uuid.uuid4().hex[:3].upper()}"
    ch = admin_client.post(
        "/api/codification/chapters",
        json={"code_prefix": prefix, "title": "Test Chapter"},
    )
    assert ch.status_code == 201
    ch_id = ch.json()["id"]
    try:
        dup_ch = admin_client.post(
            "/api/codification/chapters",
            json={"code_prefix": prefix, "title": "Duplicate Chapter"},
        )
        assert dup_ch.status_code == 409

        sec = admin_client.post(
            "/api/codification/sections",
            json={"chapter_id": ch_id, "section_number": f"{prefix}.010", "title": "Sec 1"},
        )
        assert sec.status_code == 201
        dup_sec = admin_client.post(
            "/api/codification/sections",
            json={"chapter_id": ch_id, "section_number": f"{prefix}.010", "title": "Sec 1 Dup"},
        )
        assert dup_sec.status_code == 409
    finally:
        admin_client.delete(f"/api/codification/chapters/{ch_id}")


# ------------------------------------------------------------------ editing
def test_new_sections_start_as_drafts_and_are_announced_when_published(admin_client, anon_client, chapter, notices):
    sec = add_section(admin_client, chapter, "1-1", body="Quiet hours start at 10 pm.")
    assert sec["is_published"] is False
    assert notices == []
    assert anon_client.get(f"/api/codification/sections/{sec['id']}/pdf").status_code == 404

    res = agree(admin_client, "PATCH", f"/api/codification/sections/{sec['id']}", json={"is_published": True})
    assert res.status_code == 200, res.text
    assert len(notices) == 1 and "Added" in notices[0]


def test_subscribers_hear_only_about_real_changes_to_visible_sections(admin_client, chapter, notices):
    sec = add_section(admin_client, chapter, "1-1", body="Original text.", is_published=True)
    notices.clear()
    url = f"/api/codification/sections/{sec['id']}"
    revisions = revision_count(sec["id"])

    same = {"title": "Title 1-1", "body": "Original text.", "ordinance_ref": ""}
    assert admin_client.patch(url, json=same).status_code == 200
    assert admin_client.patch(url, json={"sort_order": 5}).status_code == 200
    assert notices == []
    assert revision_count(sec["id"]) == revisions

    assert admin_client.patch(url, json={"body": "Amended text."}).status_code == 200
    assert len(notices) == 1 and "Updated" in notices[0]
    assert revision_count(sec["id"]) == revisions + 1

    # Inside an unpublished chapter residents cannot see the section, so nobody is emailed
    admin_client.patch(f"/api/codification/chapters/{chapter['id']}", json={"is_published": False})
    assert admin_client.patch(url, json={"body": "Hidden change."}).status_code == 200
    assert len(notices) == 1


def test_a_pdf_does_not_replace_text_that_changed_meanwhile_without_a_question(admin_client, chapter):
    sec = add_section(admin_client, chapter, "102", body="Original text.")
    admin_client.patch(f"/api/codification/sections/{sec['id']}", json={"body": "Newer text."})
    sent = {
        "url": f"/api/codification/sections/{sec['id']}/pdf", "headers": opened({"body": "Original text."}),
        "files": {"file": ("x.pdf", small_pdf(), "application/pdf")},
    }
    asked = question(admin_client.post(**sent, data={"replace_text": "true"}))
    assert asked["key"].startswith("overwrite code_sections") and "Body now says: “Newer text.”" in asked["because"]
    assert db_section(sec["id"])["body"] == "Newer text."
    ok(agree(admin_client, "POST", **sent, data={"replace_text": "false"}, reason="Test upload"))  # keeps the text, so nothing is lost
    assert db_section(sec["id"])["body"] == "Newer text."


def test_applying_a_split_to_text_that_changed_meanwhile_asks_first(admin_client, chapter):
    body = "101.010. PURPOSE. This sets rules.\n\n101.020. PENALTY. A violation is a misdemeanor."
    sec = add_section(admin_client, chapter, "101", body=body)
    admin_client.patch(f"/api/codification/sections/{sec['id']}", json={"body": "Newer text."})
    for action in ("split", "reformat"):
        url = f"/api/codification/sections/{sec['id']}/{action}"
        ok(admin_client.post(url, json={"body": body}, headers=opened({"body": body})))  # only a preview
        asked = question(admin_client.post(f"{url}?apply=true", json={"body": body}, headers=opened({"body": body})))
        assert asked["key"].startswith("overwrite code_sections") and "Body now says: “Newer text.”" in asked["because"]
    assert db_section(sec["id"])["body"] == "Newer text."
    out = agree(admin_client, "POST", f"/api/codification/sections/{sec['id']}/split?apply=true", json={"body": body}).json()
    assert out["applied"] is True
    assert out["updated_at"] == db_section(sec["id"])["updated_at"].isoformat()


def test_duplicate_section_number_is_a_conflict(admin_client, chapter):
    add_section(admin_client, chapter, "1-1")
    other = add_section(admin_client, chapter, "1-2")
    res = admin_client.patch(f"/api/codification/sections/{other['id']}", json={"section_number": "1-1"})
    assert res.status_code == 409
    assert "already exists" in res.json()["detail"]


# ------------------------------------------------------------------ section PDF
def test_section_pdf_lists_children_under_their_own_parent(admin_client, chapter):
    root = add_section(admin_client, chapter, "9", body="Root.")
    ids = {}
    for order, num in enumerate(["9.1", "9.2"], 1):
        ids[num] = add_section(admin_client, chapter, num, parent_id=root["id"], body=f"Body {num}.", sort_order=order)["id"]
    for num in ("9.1", "9.2"):
        add_section(admin_client, chapter, f"{num}.a", parent_id=ids[num], body=f"Body {num}.a.")

    res = admin_client.get(f"/api/codification/sections/{root['id']}/pdf")
    assert res.status_code == 200, res.text
    with pymupdf.open(stream=res.content, filetype="pdf") as doc:
        text = " ".join(page.get_text() for page in doc)
    positions = [text.index(f"Body {n}.") for n in ("9.1", "9.1.a", "9.2", "9.2.a")]
    assert positions == sorted(positions)


def test_draft_section_pdf_is_open_to_managers_only(admin_client, anon_client, applicant_client, chapter):
    sec = add_section(admin_client, chapter, "1-1", body="Draft text.")
    url = f"/api/codification/sections/{sec['id']}/pdf"
    staff = admin_client.get(url)
    assert staff.status_code == 200
    assert "no-store" in staff.headers["cache-control"]
    assert anon_client.get(url).status_code == 404
    assert applicant_client.get(url).status_code == 404


def test_public_section_pdf_leaves_out_draft_children(admin_client, anon_client, chapter):
    root = add_section(admin_client, chapter, "1", body="Public part.", is_published=True)
    add_section(admin_client, chapter, "1.1", parent_id=root["id"], body="Unreleased part.")
    res = anon_client.get(f"/api/codification/sections/{root['id']}/pdf")
    assert res.status_code == 200
    with pymupdf.open(stream=res.content, filetype="pdf") as doc:
        text = " ".join(page.get_text() for page in doc)
    assert "Public part" in text and "Unreleased part" not in text


def test_pdf_upload_keeps_typed_text_unless_asked_to_replace_it(admin_client, chapter):
    typed = add_section(admin_client, chapter, "1-1", body="Typed by the clerk.")
    out = upload(admin_client, typed["id"], section_pdf("noise"))
    assert out["has_uploaded_pdf"] is True
    assert out["body"] == "Typed by the clerk."
    assert db_section(typed["id"])["body"] == "Typed by the clerk."

    out = upload(admin_client, typed["id"], section_pdf("noise"), replace_text=True)
    assert "noise" in db_section(typed["id"])["body"]
    assert out["updated_at"] == db_section(typed["id"])["updated_at"].isoformat()

    empty = add_section(admin_client, chapter, "1-2")
    upload(admin_client, empty["id"], section_pdf("parking"))
    assert "parking" in db_section(empty["id"])["body"]


def test_a_pdf_added_to_a_section_says_nothing_of_a_number_that_it_does_not_change(admin_client, chapter):
    placeholder = "no section number was found, so a placeholder number was assigned"
    read = do_import(admin_client, chapter, [("section.pdf", section_pdf("noise"))], commit=False)
    assert [placeholder in w for w in read["warnings"]] == [True]
    section = add_section(admin_client, chapter, "1-1")
    assert upload(admin_client, section["id"], section_pdf("noise"))["warnings"] == []
    empty = add_section(admin_client, chapter, "1-2")
    assert upload(admin_client, empty["id"], make_pdf(" "))["warnings"] == [
        "section.pdf: no selectable text extracted (scanned image PDF — enable OCR or view original PDF)."]
    assert db_section(section["id"])["section_number"] == "1-1"


def test_partly_read_pdf_never_replaces_section_text(admin_client, chapter, monkeypatch):
    sec = add_section(admin_client, chapter, "1-1", body="Complete text.")
    real = section_text.parse_code_pdf

    def partial(*args, **kwargs):
        return {**real(*args, **kwargs), "unread_pages": [2], "warnings": ["Page 2 could not be read"]}

    monkeypatch.setattr(section_text, "parse_code_pdf", partial)
    out = upload(admin_client, sec["id"], section_pdf("noise"), replace_text=True)
    assert out["text_kept"] is True
    assert any("Page 2" in w for w in out["warnings"])
    assert db_section(sec["id"])["body"] == "Complete text."

    monkeypatch.setattr(bulk_workers, "parse_code_pdf", partial)
    res = agree(
        admin_client, "POST", "/api/codification/sections/bulk-action", json={"section_ids": [sec["id"]], "action": "reextract"}
    )
    assert res.status_code == 200, res.text
    assert len(res.json()["failed"]) == 1
    assert db_section(sec["id"])["body"] == "Complete text."


# ------------------------------------------------------------------ clean / split
def test_clean_and_split_accept_any_body_that_can_be_saved(admin_client, chapter):
    sec = add_section(admin_client, chapter, "1-1")
    long_body = "The council finds this necessary. " * 9000
    assert 200_000 < len(long_body) < 500_000
    for action in ("reformat", "split"):
        res = admin_client.post(f"/api/codification/sections/{sec['id']}/{action}", json={"body": long_body})
        assert res.status_code == 200, res.text


def test_split_reports_the_ordinance_it_found(admin_client, chapter):
    sec = add_section(admin_client, chapter, "101")
    body = (
        "101.010. PURPOSE. This chapter sets rules.\n\n"
        "101.020. PENALTY. A violation is a misdemeanor.\n\n(Ord. No. 2023-05, 5-14-2023)"
    )
    out = admin_client.post(f"/api/codification/sections/{sec['id']}/split", json={"body": body}).json()
    assert out["children_count"] == 2
    assert out["ordinance_ref"] == "Ord. 2023-05"
    assert out["effective_date"] == "2023-05-14"


# ------------------------------------------------------------------ bulk import
def test_import_without_overwrite_leaves_the_official_pdf_alone(admin_client, chapter):
    original = section_pdf("the original rule")
    do_import(admin_client, chapter, [("Section_101_Rule.pdf", original)])
    before = db_chapter_sections(chapter)["101"]
    assert before["object_key"]

    out = do_import(admin_client, chapter, [("Section_101_Rule.pdf", section_pdf("another rule"))], overwrite_existing=False)
    assert out["sections_skipped"] == 1
    after = db_chapter_sections(chapter)["101"]
    assert after == before
    assert stored_bytes(after["object_key"]) == original


def test_import_that_replaces_a_pdf_marks_its_accessible_version_stale(admin_client, chapter):
    do_import(admin_client, chapter, [("Section_101_Rule.pdf", section_pdf("the original rule"))])
    sec_id = db_chapter_sections(chapter)["101"]["id"]
    with pool.connection() as conn:
        conn.execute(
            "INSERT INTO accessible_html_companions (source_type, source_id, source_sha256, title, html_content, status) "
            "VALUES ('codification', %s, 'old', 'Rule', '<p>Old</p>', 'approved')",
            (sec_id,),
        )
    do_import(admin_client, chapter, [("Section_101_Rule.pdf", section_pdf("the amended rule"))])
    with pool.connection() as conn:
        status = conn.execute(
            "SELECT status FROM accessible_html_companions WHERE source_type = 'codification' AND source_id = %s", (sec_id,)
        ).fetchone()[0]
        conn.execute("DELETE FROM accessible_html_companions WHERE source_id = %s", (sec_id,))
    assert status == "stale"


def test_import_applies_the_pdf_publishing_policy(admin_client, chapter):
    # Cities start with the strict policy, and these test PDFs are untagged
    files = [("Section_101_Rule.pdf", section_pdf("a rule"))]
    out = do_import(admin_client, chapter, files, failing_pdfs_reason="")
    assert any("was not attached" in w and "import it again with a reason" in w for w in out["warnings"])
    short = admin_client.post("/api/codification/import-pdfs", files=[("files", (*files[0], "application/pdf"))], data={"failing_pdfs_reason": "1234567"})
    assert short.status_code == 400 and "at least 8 characters" in short.text
    enough = admin_client.post("/api/codification/import-pdfs", files=[("files", (*files[0], "application/pdf"))], data={"failing_pdfs_reason": "12345678"})
    assert enough.status_code == 200, enough.text
    sec = db_chapter_sections(chapter)["101"]
    assert "a rule" in sec["body"] and sec["object_key"] == ""

    out = do_import(admin_client, chapter, files)
    assert not any("was not attached" in w for w in out["warnings"])
    assert db_chapter_sections(chapter)["101"]["object_key"]


def test_renumbered_sections_keep_their_own_pdfs(admin_client, chapter, monkeypatch):
    first, second = section_pdf("dogs"), section_pdf("cats")
    files = [("Section_101_Dogs.pdf", first), ("Section_102_Cats.pdf", second)]
    tree = do_import(admin_client, chapter, files, commit=False)["chapters"]
    secs = {s["section_number"]: s for s in tree[0]["sections"]}
    secs["101"]["section_number"], secs["102"]["section_number"] = "102", "101"

    def must_not_parse(*args, **kwargs):
        raise AssertionError("files were parsed again although a reviewed tree was supplied")

    monkeypatch.setattr(import_reading, "parse_code_pdf", must_not_parse)
    do_import(admin_client, chapter, files, tree=tree)
    saved = db_chapter_sections(chapter)
    assert stored_bytes(saved["102"]["object_key"]) == first
    assert stored_bytes(saved["101"]["object_key"]) == second


def test_reviewed_zip_import_keeps_pdfs_and_large_trees(admin_client, chapter):
    buf = io.BytesIO()
    pdf = section_pdf("trees")
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("Section_301_Trees.pdf", pdf)
    files = [("code.zip", buf.getvalue())]
    tree = do_import(admin_client, chapter, files, commit=False)["chapters"]
    section = tree[0]["sections"][0]
    tree[0]["sections"] = [{**section, "section_number": number, "body": "x" * 500_000} for number in ("301", "302", "303")]
    do_import(admin_client, chapter, files, tree=tree)
    saved = db_chapter_sections(chapter)
    assert [len(saved[number]["body"]) for number in ("301", "302", "303")] == [500_000] * 3
    assert stored_bytes(saved["301"]["object_key"]) == pdf


def test_one_damaged_pdf_does_not_stop_the_batch(admin_client, chapter):
    out = do_import(
        admin_client, chapter,
        [("Broken.pdf", b"%PDF-1.4\nnot really a pdf"), ("Section_101_Good.pdf", section_pdf("fences"))],
    )
    assert [f["filename"] for f in out["failed"]] == ["Broken.pdf"]
    assert "fences" in db_chapter_sections(chapter)["101"]["body"]


def test_unnumbered_pdfs_do_not_overwrite_each_other_or_section_100(admin_client, chapter):
    add_section(admin_client, chapter, "100", body="The real section 100.")
    out = do_import(admin_client, chapter, [("Noise.pdf", section_pdf("noise")), ("Parking.pdf", section_pdf("parking"))])
    saved = db_chapter_sections(chapter)
    assert len(saved) == 3
    assert saved["100"]["body"] == "The real section 100."
    assert sum("no section number was found" in w for w in out["warnings"]) == 2


def test_linked_pdf_sync_pages_through_every_section(admin_client, chapter):
    for i in range(5):
        add_section(admin_client, chapter, f"1-{i}")
    seen, offset = 0, 0
    while offset is not None:
        res = agree(
            admin_client, "POST", "/api/codification/import-linked-pdfs", json={"chapter_id": chapter["id"], "limit": 2, "offset": offset}
        )
        assert res.status_code == 200, res.text
        out = res.json()
        assert out["total"] == 5
        seen += out["skipped"]
        offset = out["next_offset"]
    assert seen == 5


def test_discovered_links_fit_the_import_limits(monkeypatch):
    long_url = "https://example.com/" + "a" * 2100 + ".pdf"
    page = f'<a href="https://example.com/a.pdf">{"Long label " * 60}</a><a href="{long_url}">Too long</a>'
    monkeypatch.setattr(url_discovery, "is_safe_public_http_url", lambda url: True)
    monkeypatch.setattr(url_discovery, "_fetch_public_html", lambda url: (url, page))
    out = url_discovery._discover_urls_worker(url_discovery.DiscoverUrlsIn(page_url="https://example.com/"))
    assert [it["url"] for it in out["items"]] == ["https://example.com/a.pdf"]
    for it in out["items"]:
        bulk_import.ImportUrlItem(url=it["url"], title=it["title"], link_text=it["link_text"])
    assert any("over 2048 characters" in w for w in out["warnings"])


def test_import_without_publishing_leaves_public_text_alone(admin_client, anon_client, chapter):
    public = add_section(admin_client, chapter, "1", body="Adopted text.", is_published=True)
    draft = add_section(admin_client, chapter, "2", body="Old draft.")
    sections = [
        {"section_number": "1", "title": "New", "body": "Proposed text.", "children": [
            {"section_number": "1.1", "title": "Child", "body": "Proposed child."},
        ]},
        {"section_number": "2", "title": "Draft", "body": "New draft."},
    ]
    out = import_tree(admin_client, chapter, sections, publish_immediately=False)
    assert out["published_skipped"] == 1 and out["sections_updated"] == 1
    assert any("left unchanged" in w and "1" in w for w in out["warnings"])
    assert not any(k.startswith("_") for k in out)
    assert db_section(public["id"])["body"] == "Adopted text."
    assert db_section(draft["id"])["body"] == "New draft."
    assert "Proposed" not in anon_client.get("/api/codification/public").text

    out = import_tree(admin_client, chapter, sections, publish_immediately=True)
    assert out["published_skipped"] == 0
    assert db_section(public["id"])["body"] == "Proposed text."


def test_clean_and_split_previews_follow_demo_mode_and_a_rate_limit(admin_client, chapter, monkeypatch):
    sec = add_section(admin_client, chapter, "1-1", body="Text.")
    urls = [f"/api/codification/sections/{sec['id']}/{action}" for action in ("reformat", "split")]
    monkeypatch.setattr(section_text, "is_rate_limiting_enabled", lambda: True)
    codes = [admin_client.post(urls[n % 2], json={"body": "Text."}).status_code for n in range(31)]
    assert codes == [200] * 30 + [429]
    monkeypatch.setattr(section_text, "is_rate_limiting_enabled", lambda: False)
    monkeypatch.setattr("app.auth.config.is_demo_mode", lambda: True)
    assert [admin_client.post(u, json={"body": "Text."}).status_code for u in urls] == [403, 403]


def test_codification_demo_guard_and_webhook_error_sanitization(admin_client, monkeypatch):
    # import-pdfs blocked in DEMO_MODE
    monkeypatch.setenv("DEMO_MODE", "1")
    r_demo = admin_client.post(
        "/api/codification/import-pdfs",
        files={"files": ("test.pdf", b"%PDF-1.4\n%%EOF", "application/pdf")},
    )
    assert r_demo.status_code == 403
    monkeypatch.delenv("DEMO_MODE", raising=False)

    # Outbound webhook delivery sanitizes raw connection/DNS exceptions
    with pool.connection() as conn:
        wid = conn.execute(
            "INSERT INTO outbound_webhooks (name, target_url, secret, events, enabled, created_by) "
            "VALUES (%s, 'https://example.com/hook', 'whsec_test', '[\"*\"]'::jsonb, TRUE, 'admin') RETURNING id",
            (f"Sanitize Hook {uuid.uuid4().hex[:6]}",),
        ).fetchone()[0]

    def _fail_urlopen(*_args, **_kwargs):
        raise OSError("gaierror: internal-dns.corp.local failed on fd 17")

    from app.other_sites import external_search

    monkeypatch.setattr(external_search, "ssrf_safe_urlopen", _fail_urlopen)
    delivery = webhook_delivery.send_delivery(wid, "https://example.com/hook", "whsec_test", "webhook.test", {"ok": True})
    assert delivery["success"] is False
    assert "internal-dns.corp.local" not in delivery["error_message"]
    assert "Delivery failed" in delivery["error_message"]


class SectionsTests(unittest.TestCase):
    def test_section_pdf_and_image_require_published_ancestors(self):
        req = MagicMock()

        conn_pdf = _FakeConn([
            [row(
                section_number="1.01", title="Child", body="body", ordinance_ref="", effective_date="",
                source_pdf_url="", object_key="", code_prefix="Ch1", chapter_title="Chapter 1", chapter_id=1,
            )],
            [(False,)],  # ancestor unpublished
        ])

        @contextmanager
        def _ctx_pdf():
            yield conn_pdf

        with (
            patch.object(code_pdfs, "is_public_card_enabled", return_value=True),
            patch.object(code_pdfs, "pool", type("_P", (), {"connection": staticmethod(_ctx_pdf)})()),
            patch.object(codif_routes, "current_user", return_value=None),
            self.assertRaises(HTTPException) as ctx_pdf,
        ):
            codif_routes.get_section_pdf(10, req)
        self.assertEqual(ctx_pdf.exception.status_code, 404)

        conn_img = _FakeConn([
            [row(is_published=True, chapter_published=True)],
            [(False,)],  # ancestor unpublished
        ])

        @contextmanager
        def _ctx_img():
            yield conn_img

        with (
            patch.object(codif_routes, "is_public_card_enabled", return_value=True),
            patch.object(codif_routes, "current_user", return_value=None),
            patch.object(codif_routes, "pool", type("_P", (), {"connection": staticmethod(_ctx_img)})()),
            self.assertRaises(HTTPException) as ctx_img,
        ):
            codif_routes.serve_section_image(10, "abcdef123456.png", req)
        self.assertEqual(ctx_img.exception.status_code, 404)

    def test_codification_mutations_enforce_demo_mode(self):
        user = {"username": "demo"}
        with patch("app.auth.config.is_demo_mode", return_value=True):
            with self.assertRaises(HTTPException) as c1:
                codif_routes.create_chapter(codif_routes.ChapterIn(code_prefix="Ch1", title="General"), user)
            self.assertEqual(c1.exception.status_code, 403)
            with self.assertRaises(HTTPException) as c2:
                codif_routes.update_chapter(1, codif_routes.ChapterPatch(title="General"), user)
            self.assertEqual(c2.exception.status_code, 403)
            with self.assertRaises(HTTPException) as c3:
                codif_routes.create_section(codif_routes.SectionIn(chapter_id=1, section_number="1.01", title="Sec"), user)
            self.assertEqual(c3.exception.status_code, 403)
            with self.assertRaises(HTTPException) as c4:
                codif_routes.update_section(1, codif_routes.SectionPatch(title="Sec"), user)
            self.assertEqual(c4.exception.status_code, 403)

    def test_upsert_section_tree_depth_node_limit_and_parent_cycle_check(self):
        conn = _FakeConn_2([])
        stats = {"sections_created": 0, "sections_updated": 0, "sections_skipped": 0, "children_created": 0, "children_updated": 0, "warnings": []}
        with self.assertRaises(HTTPException) as ctx_depth:
            import_saving.upsert_section_tree(
                conn, 1, [{"section_number": "1.01"}], None, True, {"username": "admin"}, stats, {}, "ch1",
                depth=import_saving._MAX_TREE_DEPTH + 1,
            )
        self.assertEqual(ctx_depth.exception.status_code, 400)

        with self.assertRaises(HTTPException) as ctx_nodes:
            import_saving.upsert_section_tree(
                conn, 1, [{"section_number": "1.01"}], None, True, {"username": "admin"}, stats, {}, "ch1",
                node_counter=[import_saving._MAX_TREE_NODES],
            )
        self.assertEqual(ctx_nodes.exception.status_code, 400)

        # Overwriting an existing section calls validate_parent_ref
        conn_ovr = _FakeConn_2([
            [(0,)],
            [row(
                id=10, parent_id=None, node_type="section", title="Old Title", article="", body="",
                ordinance_ref="", effective_date="", object_key="", source_pdf_url="",
            )],
        ])
        with (
            patch.object(import_saving, "validate_parent_ref") as val_mock,
            self.assertRaises(HTTPException) as ctx_cyc,
        ):
            val_mock.side_effect = HTTPException(status_code=400, detail="cycle")
            import_saving.upsert_section_tree(
                conn_ovr, 1, [{"section_number": "1.01", "title": "New"}], 99, True, {"username": "admin"}, stats, {}, "ch1"
            )
        self.assertEqual(ctx_cyc.exception.status_code, 400)
        val_mock.assert_called_once_with(conn_ovr, 1, 10, 99)
