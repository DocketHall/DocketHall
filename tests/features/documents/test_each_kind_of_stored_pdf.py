"""What the PDF tools list, repair and publish for each kind of document that keeps a PDF."""

import hashlib
import io

import pytest

from tests.features.documents.test_stored_pdf_repair import AGENDA_FILES, AUDIT, make_notice, repair, text_pdf, upload
from tests.support.agendas import finalize, make_agenda
from tests.support.integrations import audits
from tests.support.payments import clerk, ok, sql
from tests.support.questions import agree

WHERE_KEPT = {
    "agenda_document": ("agenda_documents", "object_key"),
    "agenda_packet": ("agendas", "uploaded_packet_key"),
    "agenda_minutes": ("agendas", "uploaded_minutes_key"),
    "notice": ("city_notices", "attachment_key"),
    "codification": ("code_sections", "object_key"),
    "record": ("repository_files", "object_key"),
}
KINDS = list(WHERE_KEPT)
MANAGE = {
    **dict.fromkeys(AGENDA_FILES, "agendas.manage"),
    "notice": "notices.manage",
    "codification": "codification.manage",
    "record": "records.manage",
}


def make_section(admin) -> int:
    from app.storage import document_bucket, document_storage

    raw, key = text_pdf(), "codification/fences.pdf"
    chapter = ok(admin.post("/api/codification/chapters", json={"code_prefix": "9", "title": "Land", "is_published": True}), 201)["id"]
    number = ok(agree(admin, "POST", "/api/codification/sections", json={
        "chapter_id": chapter, "section_number": "9.01", "title": "Fences", "body": "Text", "is_published": True}), 201)["id"]
    document_storage().put_object(document_bucket(), key, io.BytesIO(raw), length=len(raw), content_type="application/pdf")
    sql("UPDATE code_sections SET object_key = %s WHERE id = %s", key, number)
    return number


def make_record(admin) -> int:
    record = ok(agree(admin, "POST", "/api/records", json={"title": "Lease", "category": "Contract", "is_public": True}), 201)["id"]
    ok(agree(admin, "POST", f"/api/records/{record}/files", files={"file": ("lease.pdf", text_pdf(), "application/pdf")},
                  reason="A test run"), 201)
    return sql("SELECT max(id) FROM repository_files")[0]


@pytest.fixture()
def documents(admin_client) -> dict[str, int]:
    """One of each kind, by its number."""
    agenda = make_agenda(admin_client, "Budget", title="Council", meeting_date="2027-03-01")
    return {
        **{kind: upload(admin_client, agenda, kind) for kind in AGENDA_FILES},
        "notice": make_notice(admin_client),
        "codification": make_section(admin_client),
        "record": make_record(admin_client),
    }


def stored_key(kind, number) -> str:
    table, column = WHERE_KEPT[kind]
    return sql(f"SELECT {column} FROM {table} WHERE id = %s", number)[0]


def test_the_audit_lists_every_kind_in_a_fixed_order(admin_client, documents):
    from app.db import pool
    from app.pdf_accessibility.stored_audit import _collect_audit_targets

    with pool.connection() as conn:
        listed = _collect_audit_targets(conn)
    assert [(t["source_type"], t["source_id"], t["module"], t["filename"]) for t in listed] == [
        ("agenda_document", documents["agenda_document"], "Agendas", "a.pdf"),
        ("agenda_packet", documents["agenda_packet"], "Agendas", "packet.pdf"),
        ("agenda_minutes", documents["agenda_minutes"], "Agendas", "minutes.pdf"),
        ("notice", documents["notice"], "City Notices", "a.pdf"),
        ("codification", documents["codification"], "City Code", "9.01.pdf"),
        ("record", documents["record"], "Records", "lease.pdf"),
    ]
    titles = {t["source_type"]: t["title"] for t in listed}
    assert titles["agenda_document"]
    assert titles["agenda_packet"] == "Council — Packet (1 Mar 2027)"
    assert titles["agenda_minutes"] == "Council — Minutes (1 Mar 2027)"
    assert titles["notice"] == "Hearing" and titles["codification"] == "§9.01 — Fences"
    assert titles["record"]
    for target in listed:
        assert target["object_key"] == stored_key(target["source_type"], target["source_id"])


@pytest.mark.usefixtures("documents")
@pytest.mark.parametrize(("name", "kinds"), [
    ("Agendas", set(AGENDA_FILES)), ("city notices", {"notice"}), ("City Code", {"codification"}), ("Records", {"record"}),
])
def test_the_audit_can_be_limited_to_one_module(admin_client, name, kinds):
    items = ok(admin_client.get(AUDIT, params={"module": name}))["items"]
    assert {i["source_type"] for i in items} == kinds


@pytest.mark.usefixtures("documents")
def test_every_file_is_compared_with_the_name_of_its_record(admin_client, monkeypatch):
    from app.pdf import check as pdf_check

    asked, real = {}, pdf_check.check_pdf_compliance

    def check(raw, filename="", context_note="", expected_title=""):
        asked[filename] = expected_title
        return real(raw, filename=filename)

    monkeypatch.setattr(pdf_check, "check_pdf_compliance", check)
    for kind in ("agenda_document", "notice"):  # both are called a.pdf
        asked.clear()
        ok(admin_client.get(AUDIT, params={"module": "Agendas" if kind == "agenda_document" else "City Notices"}))
        assert asked["a.pdf"] == ("a.pdf" if kind == "agenda_document" else "Hearing")
    ok(admin_client.get(AUDIT))
    assert asked["packet.pdf"] == "Council — Packet (1 Mar 2027)" and asked["minutes.pdf"] == "Council — Minutes (1 Mar 2027)"
    assert asked["9.01.pdf"] == "§9.01 — Fences" and asked["lease.pdf"]


def test_files_residents_open_themselves_come_first(admin_client, documents):
    items = ok(admin_client.get(AUDIT))["items"]
    extra = {i["source_type"]: i["priority_score"] - max(0, 100 - i["score"]) for i in items}
    assert set(extra) == set(documents)
    lower = {kind for kind, score in extra.items() if score == min(extra.values())}
    assert lower == {"agenda_minutes"}


@pytest.mark.parametrize("kind", KINDS)
def test_a_repair_replaces_the_file_and_records_it(admin_client, documents, kind):
    number, old = documents[kind], stored_key(kind, documents[kind])
    res = ok(repair(admin_client, kind, number))
    assert res["object_key"] == stored_key(kind, number) != old
    new = admin_client.get(f"{AUDIT}/{kind}/{number}/file").content
    assert new != text_pdf() and new.startswith(b"%PDF-")
    assert admin_client.get(f"{AUDIT}/{kind}/{number}/original").content != new
    assert audits("pdf.remediate")[-1][1:] == ("pdf.remediate", kind, str(number))
    if kind in ("agenda_document", "record"):
        table = WHERE_KEPT[kind][0]
        assert sql(f"SELECT size_bytes, sha256 FROM {table} WHERE id = %s", number) == (len(new), hashlib.sha256(new).hexdigest())


@pytest.mark.parametrize("kind", KINDS)
def test_each_kind_needs_its_own_permission(documents, kind):
    from app.registry import needs_permission

    path = f"/api/pdf/companions/{kind}/{documents[kind]}"
    assert clerk(MANAGE[kind]).get(path).status_code == 404  # allowed, and nothing is saved yet
    other = clerk(next(p for p in MANAGE.values() if p != MANAGE[kind])).get(path)
    assert other.status_code == 403
    assert other.json()["detail"] == needs_permission(MANAGE[kind])
    assert MANAGE[kind] not in other.json()["detail"]
    assert clerk("gallery.manage").get(path).json()["detail"] == "Insufficient permissions"


@pytest.mark.parametrize("kind", KINDS)
def test_only_records_and_notices_can_be_a_web_page_alone(admin_client, documents, kind):
    url = f"/api/pdf/companions/{kind}/{documents[kind]}"
    ok(admin_client.put(url, json={"title": "Web", "html_content": "<p>Water rates</p>"}))
    checks = dict.fromkeys(("numbers_dates_checked", "headings_tables_order_checked", "alt_text_checked"), True)
    res = admin_client.post(f"{url}/approve", json={**checks, "publication": "web_only"})
    if kind in ("record", "notice"):
        assert ok(res)["publication"] == "web_only"
    else:
        assert res.status_code == 400 and "cannot be retired" in res.json()["detail"]


def test_the_public_archive_links_to_each_kind_of_file(admin_client, anon_client):
    with_packet = make_agenda(admin_client, "Budget")
    upload(admin_client, with_packet, "agenda_packet")
    upload(admin_client, with_packet, "agenda_minutes")
    attached = make_agenda(admin_client, "Roads")
    document = upload(admin_client, attached, "agenda_document")
    for agenda in (with_packet, attached):
        finalize(admin_client, agenda["id"])
    sql("UPDATE agendas SET minutes_status = 'approved' WHERE id = %s", with_packet["id"])
    notice, section, record = make_notice(admin_client), make_section(admin_client), make_record(admin_client)
    sql("UPDATE city_notices SET is_published = TRUE, publish_at = now() - interval '1 day' WHERE id = %s", notice)
    usual = {
        ("agenda_document", document): f"/api/agendas/public/{attached['id']}/documents/{document}/file",
        ("agenda_packet", with_packet["id"]): f"/api/agendas/public/{with_packet['id']}/packet.pdf",
        ("agenda_minutes", with_packet["id"]): f"/api/agendas/public/{with_packet['id']}/minutes.pdf",
        ("notice", notice): f"/api/notices/public/{notice}/attachment",
        ("codification", section): f"/api/codification/sections/{section}/pdf",
        ("record", record): f"/api/records/public/files/{record}/download",
    }
    for kind, number in usual:
        sql("INSERT INTO pdf_triage_status (source_type, source_id, triage_status, exemption_type) "
            "VALUES (%s, %s, 'archived_exempt', 'archived_web')", kind, number)
    items = ok(anon_client.get("/api/pdf/public/archive?format=json"))["items"]
    files = {(kind, number): f"/api/pdf/public/archive/{kind}/{number}/file" for kind, number in usual}
    assert {(i["source_type"], i["source_id"]): i["url"] for i in items} == files
    for (kind, number), address in usual.items():
        moved = anon_client.get(address, follow_redirects=False)
        entry = f"/api/pdf/public/archive?format=html&document={kind}:{number}"
        assert (moved.status_code, moved.headers["location"]) == (303, entry), kind
        assert files[kind, number] in anon_client.get(entry).text
        assert anon_client.get(files[kind, number]).content.startswith(b"%PDF-")


def test_an_unknown_kind_is_refused(admin_client):
    res = admin_client.get(f"{AUDIT}/permit/1/file")
    assert (res.status_code, res.json()["detail"]) == (400, "Unsupported PDF source type")
    assert admin_client.put("/api/pdf/triage/permit/1", json={"triage_status": "active"}).status_code == 400


def test_nothing_is_left_of_a_kind_whose_module_was_removed(admin_client, anon_client, documents, monkeypatch):
    from app import registry

    for table, columns in (("accessible_html_companions", "html_content, status, published_at"),
                           ("pdf_triage_status", "exempt_reason, triage_status, updated_at")):
        state = "approved" if table == "accessible_html_companions" else "active"
        sql(f"INSERT INTO {table} (source_type, source_id, {columns}) VALUES ('record', %s, 'x', %s, now())", documents["record"], state)
    rest = {mid: mod for mid, mod in registry._REGISTERED.items() if mid != "records"}
    monkeypatch.setattr(registry, "_REGISTERED", rest)
    assert "record" not in {i["source_type"] for i in ok(admin_client.get(AUDIT))["items"]}
    assert admin_client.get(f"{AUDIT}/record/{documents['record']}/file").status_code == 400
    assert ok(anon_client.get("/api/pdf/public/companions"))["items"] == []


def test_a_module_can_bring_a_kind_of_its_own(admin_client, monkeypatch):
    from app import registry
    from app.registry.module_parts import Files, PublicSite, StoredPdfKind, StoredPdfTable
    from app.registry import CivicModule

    number = make_notice(admin_client)
    plans = StoredPdfKind(
        "plan", "plans", "plans.manage", "Plans", position=5,
        stored_in=StoredPdfTable("city_notices", "attachment_key", title_sql="'Plan: ' || title", filename_sql="'plan.pdf'"),
        public_url=lambda _conn, plan: f"/plans/{plan}",
        is_public=lambda _conn, _plan: True,
    )
    module = CivicModule(
        id="plans", name="Plans", description="Plans", files=Files(pdfs=(plans,)),
        public=PublicSite(accessibility_warnings=lambda _conn: ["Check the plans."]),
    )
    monkeypatch.setattr(registry, "_REGISTERED", {**registry._REGISTERED, "plans": module})
    monkeypatch.setattr("app.pdf_accessibility.stored_audit.is_module_enabled", lambda _module: True)
    report = ok(admin_client.get(AUDIT))
    assert [(i["source_type"], i["title"]) for i in report["items"] if i["module"] == "Plans"] == [("plan", "Plan: Hearing")]
    assert "Check the plans." in report["warnings"]
    assert clerk("plans.manage").get(f"/api/pdf/companions/plan/{number}").status_code == 404
    assert clerk("records.manage").get(f"/api/pdf/companions/plan/{number}").status_code == 403
