"""A stored file is deleted only when no record names it any more, whichever record is deleted first."""

import psycopg
import pytest

from tests.support.payments import make_permit, ok, sql, uid
from tests.support.platform import another_city, store, stored
from tests.support.pdf_files import small_pdf
from tests.support.questions import agree


@pytest.fixture()
def shared_survey(admin_client):
    """A survey uploaded on a permit, which the parcel lists too. Answers with the permit, the parcel and the file."""
    parcel_id = f"P-{uid()}"
    parcel = ok(admin_client.post("/api/permits/parcels", json={"parcel_id": parcel_id, "address": "7 Survey Ln"}), 201)
    permit = make_permit(admin_client, admin_client, parcel_id=parcel_id, property_address="7 Survey Ln")
    ok(admin_client.post(f"/api/permits/{permit['id']}/documents", data={"doc_category": "Survey"},
                         files={"file": ("lot.pdf", small_pdf(), "application/pdf")}), 201)
    key, survey = sql("SELECT object_key, id FROM property_surveys WHERE property_id = %s", parcel["id"])
    assert sql("SELECT object_key FROM permit_documents WHERE permit_id = %s", permit["id"]) == (key,)
    return permit, parcel, key, survey


def test_a_parcel_keeps_its_survey_when_the_permit_is_deleted(admin_client, shared_survey):
    permit, parcel, key, survey = shared_survey
    ok(agree(admin_client, "DELETE", f"/api/permits/{permit['id']}"))
    assert key in stored()
    assert admin_client.get(f"/api/permits/surveys/{survey}/download").status_code == 200
    ok(agree(admin_client, "DELETE", f"/api/permits/parcels/{parcel['id']}"))
    assert key not in stored()


def test_a_permit_keeps_its_document_when_the_parcel_is_deleted(admin_client, shared_survey):
    permit, parcel, key, _ = shared_survey
    ok(agree(admin_client, "DELETE", f"/api/permits/parcels/{parcel['id']}"))
    assert key in stored()
    ok(agree(admin_client, "DELETE", f"/api/permits/{permit['id']}"))
    assert key not in stored()


def _unused(*keys):
    from app.db import pool
    from app.registry.file_use import unused_files

    with pool.connection() as conn:
        return unused_files(conn, list(keys))


def test_nothing_to_check_is_nothing_to_delete(api_client):
    assert _unused() == _unused("") == []


@pytest.fixture()
def oakridge(admin_client, monkeypatch):
    with another_city(monkeypatch) as city:
        yield city


@pytest.mark.parametrize("saved_as", ["branding/logo.png", "tenants/oakridge/branding/logo.png"])
def test_a_name_with_or_without_the_citys_folder_is_the_same_file(oakridge, saved_as):
    from app.tenancy import tenant_context

    with tenant_context(*oakridge):
        sql("UPDATE site_settings SET city_logo_key = %s", saved_as)
        assert _unused("tenants/oakridge/branding/logo.png", "branding/logo.png", "branding/old.png") == ["branding/old.png"]


def test_a_picture_named_only_in_the_text_of_the_city_code_is_in_use(admin_client):
    chapter = sql("INSERT INTO code_chapters (code_prefix, title) VALUES (%s, 'Zoning') RETURNING id", uid())[0]
    section = sql("INSERT INTO code_sections (chapter_id, section_number, title, body) "
                  "VALUES (%s, '1.01', 'Map', '<img src=\"/api/codification/images/1/aaaaaaaaaaaa.png\">') RETURNING id", chapter)[0]
    used, unused = (f"codification/images/1/{name}.png" for name in ("a" * 12, "b" * 12))
    assert _unused(used, unused) == [unused]
    sql("UPDATE code_sections SET body = '' WHERE id = %s", section)
    assert _unused(used, unused) == [used, unused]


def test_files_are_kept_when_it_is_not_known_whether_they_are_used(api_client, monkeypatch):
    from app.registry import file_use

    def fail(*_):
        raise psycopg.OperationalError("the database went away")

    store("notices/a.pdf", b"a")
    with monkeypatch.context() as patched:
        patched.setattr(file_use, "unused_files", fail)
        file_use.remove_unused_files(["notices/a.pdf"])
    assert "notices/a.pdf" in stored()
    file_use.remove_unused_files(["", "notices/a.pdf"])
    assert "notices/a.pdf" not in stored()


@pytest.mark.parametrize(("sent", "kept"), [
    ('survey "A" & é.pdf', 'survey "A" & é.pdf'),
    ("100%25 done.pdf", "100%25 done.pdf"),  # only the marks that a browser sends as codes
])
def test_a_file_keeps_the_name_it_had(admin_client, applicant_client, sent, kept):
    """A browser sends a quote in a name as %22, and that was stored and emailed."""
    permit = make_permit(admin_client, applicant_client)
    ok(applicant_client.post(
        f"/api/permits/{permit['id']}/documents", files={"file": (sent, small_pdf(), "application/pdf")}, data={"doc_category": "Other"},
    ), 201)
    assert sql("SELECT filename FROM permit_documents WHERE permit_id = %s", permit["id"]) == (kept,)


def test_every_reader_of_uploads_undoes_the_codes():
    from tests.support.paths import REPO

    reads_itself = REPO / "api/app/modules/codification/bulk_import.py"  # see tests/rules/test_upload_rules.py
    assert "undo_codes_in_name(up)" in reads_itself.read_text(encoding="utf-8")
