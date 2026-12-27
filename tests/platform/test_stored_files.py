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


"""Every file the city stores: what is accepted, how it is given back, and that nothing is lost or left behind."""

import pytest
from psycopg.errors import RaiseException

from tests.support.agendas import make_agenda
from tests.support.complaints import picture as picture_of
from tests.support.payments import make_permit, ok, sql, uid
from tests.support.platform import (
    PDF,
    another_city,
    browser,
    fail_writes_to,
    picture,
    sign_up,
    store,
    stored,
    unstore,
    while_changing,
)
from tests.support.questions import agree
from tests.support.website import read_stored

PAGE = b"<html><script>alert(1)</script></html>"
WAIVED = {"override_reason": "Stand-in file for this test"}


class Kind:
    """A kind of attachment: its parent row, where it is uploaded, where its name is kept, and where it is read."""

    def __init__(self, parent, parents, upload, table, read, *, key="object_key", name="filename", public=False):
        self.parent, self.parents, self.upload, self.table = parent, parents, upload, table
        self.read, self.key, self.name, self.public = read, key, name, public

    def send(self, client, number, raw=PDF, name="plan.pdf"):
        return client.post(self.upload.format(number), files={"file": (name, raw, "application/pdf")},
                           data={**WAIVED, "auto_extract": "false", "supersede_existing": "false"})

    def newest(self, column):
        return sql(f"SELECT {column} FROM {self.table} ORDER BY id DESC LIMIT 1")[0]


def _agenda_item(admin):
    agenda = make_agenda(admin, "Budget")
    return f"{agenda['id']}/items/{agenda['items'][0]['id']}"


def _backlog_item(admin):
    ok(admin.post("/api/agendas/backlog", json={"title": "Later"}), 201)
    return sql("SELECT max(id) FROM agenda_items")[0]


def _row(path, body, status=201):
    return lambda admin: ok(agree(admin, "POST", path, json=body() if callable(body) else body), status)["id"]


def _foia(admin):
    ok(admin.post("/api/records/requests/public", json={"requester_name": "Pat", "subject": "Minutes"}), 201)
    return sql("SELECT max(id) FROM public_records_requests")[0]


def _complaint(admin):
    ok(admin.post("/api/complaints", json={"conduct_description": "Tall grass", "subject_property_address": "1 Elm St"}))
    return sql("SELECT max(id) FROM complaints")[0]


def _section(admin):
    chapter = ok(admin.post("/api/codification/chapters", json={"code_prefix": uid(), "title": "Zoning", "is_published": True}), 201)["id"]
    return ok(admin.post("/api/codification/sections", json={
        "chapter_id": chapter, "section_number": uid(), "title": "Setbacks", "body": "Text", "is_published": True}), 201)["id"]


def _contractor():
    return {"license_number": f"LIC-{uid()}", "business_name": "Oakridge Builders"}


KINDS = {
    "agenda item": Kind(_agenda_item, "agenda_items", "/api/agendas/{}/documents", "agenda_documents",
                        lambda parent, doc: f"/api/agendas/{parent.split('/')[0]}/documents/{doc}/download"),
    "backlog item": Kind(_backlog_item, "agenda_items", "/api/agendas/backlog/{}/documents",
                         "agenda_documents", lambda parent, doc: f"/api/agendas/backlog/documents/{doc}/download"),
    "notice": Kind(_row("/api/notices", {"title": "Bid", "category": "bid", "is_published": True}), "city_notices",
                   "/api/notices/{}/attachment", "city_notices", lambda parent, doc: f"/api/notices/public/{parent}/attachment",
                   key="attachment_key", name="attachment_filename", public=True),
    "code section": Kind(_section, "code_sections", "/api/codification/sections/{}/pdf", "code_sections",
                         lambda parent, doc: f"/api/codification/sections/{parent}/pdf", name="section_number"),
    "record": Kind(_row("/api/records", {"title": "Lease", "is_public": True}), "repository_documents", "/api/records/{}/files",
                   "repository_files", lambda parent, doc: f"/api/records/files/{doc}/download"),
    "public record": Kind(_row("/api/records", {"title": "Lease", "is_public": True}), "repository_documents", "/api/records/{}/files",
                          "repository_files", lambda parent, doc: f"/api/records/public/files/{doc}/download", public=True),
    "records request": Kind(_foia, "public_records_requests", "/api/records/requests/{}/fulfillment-file", "public_records_requests",
                            lambda parent, doc: f"/api/records/requests/{parent}/fulfillment-file",
                            key="fulfillment_object_key", name="fulfillment_filename"),
    "permit": Kind(lambda admin: make_permit(admin, admin)["id"], "permits", "/api/permits/{}/documents", "permit_documents",
                   lambda parent, doc: f"/api/permits/{parent}/documents/{doc}/download"),
    "parcel survey": Kind(lambda admin: sql("INSERT INTO permit_parcels (parcel_id, address) VALUES (%s, '1 Elm St') RETURNING id", uid())[0],
                          "permit_parcels", "/api/permits/parcels/{}/surveys", "property_surveys",
                          lambda parent, doc: f"/api/permits/surveys/{doc}/download"),
    "contractor": Kind(_row("/api/permits/contractors", _contractor), "contractor_licenses", "/api/permits/contractors/{}/documents",
                       "contractor_documents", lambda parent, doc: f"/api/permits/contractors/{parent}/documents/{doc}/download"),
    "contractor insurance": Kind(_row("/api/permits/contractors", _contractor), "contractor_licenses", "/api/permits/contractors/{}/coi",
                                 "contractor_licenses", lambda parent, doc: f"/api/permits/contractors/{parent}/coi/download",
                                 key="coi_object_key", name="coi_filename"),
    "complaint": Kind(_complaint, "complaints", "/api/complaints/{}/documents", "complaint_documents",
                      lambda parent, doc: f"/api/complaints/documents/{doc}/download"),
}


@pytest.fixture(params=KINDS)
def kind(request, api_client):
    return KINDS[request.param]


def _row_id(parent):
    return str(parent).split("/")[-1]


def test_a_file_must_be_what_its_name_says(kind, admin_client):
    parent, before = kind.parent(admin_client), stored()
    names = ("plan.pdf", "plan.png", "plan.jpg", "plan.docx", "plan.html")
    assert [kind.send(admin_client, parent, PAGE, name).status_code for name in names] == [400] * len(names)
    assert stored() == before
    assert kind.send(admin_client, parent).status_code in (200, 201)


def test_a_buyers_file_must_be_what_its_name_says_before_the_order_is_looked_up(anon_client):
    def send(raw):
        return anon_client.post("/api/calendar/spots/public/orders/no-such-order/details", data={"payload": "{}"},
                                files={"file": ("proof.pdf", raw, "application/pdf")}).status_code

    assert (send(PAGE), send(PDF)) == (400, 404)


def test_only_a_file_that_is_what_it_claims_opens_in_the_browser(kind, admin_client):
    parent = kind.parent(admin_client)
    assert kind.send(admin_client, parent).status_code in (200, 201)
    url, key = kind.read(parent, kind.newest("id")), kind.newest(kind.key)

    shown = admin_client.get(url)
    # Evidence is stored without its private details, so not as it was sent.
    assert shown.content == (read_stored(key) if kind is KINDS["complaint"] else PDF)
    if kind is not KINDS["records request"]:  # always a download
        assert shown.headers["content-type"] == "application/pdf"
        assert shown.headers["content-disposition"].startswith("inline")

    store(key, PAGE)
    res = admin_client.get(url)
    assert res.content == PAGE
    assert res.headers["content-type"] == "application/octet-stream"
    assert res.headers["content-disposition"].startswith("attachment")
    assert res.headers["x-content-type-options"] == "nosniff"
    assert ("private" in res.headers["cache-control"]) is not kind.public


def test_an_attachment_opened_from_the_agenda_packet_is_checked_too(admin_client):
    kind = KINDS["agenda item"]
    parent = kind.parent(admin_client)
    assert kind.send(admin_client, parent).status_code in (200, 201)
    agenda, number = sql("SELECT i.agenda_id, d.id FROM agenda_documents d JOIN agenda_items i ON i.id = d.agenda_item_id")
    url = f"/api/agendas/public/{agenda}/documents/{number}/file"
    assert admin_client.get(url).headers["content-disposition"].startswith("inline")
    store(kind.newest(kind.key), PAGE)
    assert admin_client.get(url).headers["content-disposition"].startswith("attachment")


def test_a_file_name_cannot_add_anything_to_the_answer(kind, admin_client):
    parent = kind.parent(admin_client)
    assert kind.send(admin_client, parent).status_code in (200, 201)
    sql(f"UPDATE {kind.table} SET {kind.name} = %s WHERE id = %s", 'a"; x="\r\nSet-Cookie: a=b\r\n.pdf', kind.newest("id"))
    res = admin_client.get(kind.read(parent, kind.newest("id")))
    name = res.headers["content-disposition"].split("filename=", 1)[1]
    assert res.status_code == 200
    assert name[0] == name[-1] == '"'
    assert not set(name[1:-1]) & set('";\r\n =:')
    assert "set-cookie" not in res.headers


def test_a_file_missing_from_storage_is_not_found(kind, admin_client):
    parent = kind.parent(admin_client)
    assert kind.send(admin_client, parent).status_code in (200, 201)
    unstore(kind.newest(kind.key))
    assert admin_client.get(kind.read(parent, kind.newest("id"))).status_code == 404


def test_checking_or_opening_a_missing_file_elsewhere_is_not_found(admin_client):
    item, record = KINDS["agenda item"], KINDS["record"]
    for kind in (item, record):
        assert kind.send(admin_client, kind.parent(admin_client)).status_code in (200, 201)
    agenda, number = sql("SELECT i.agenda_id, d.id FROM agenda_documents d JOIN agenda_items i ON i.id = d.agenda_item_id")
    file = record.newest("id")
    urls = (
        f"/api/agendas/public/{agenda}/documents/{number}/file",
        f"/api/records/files/{file}/compliance",
        f"/api/pdf/audit/record/{file}/file",
    )
    assert [admin_client.get(url).status_code for url in urls] == [200] * 3
    for kind in (item, record):
        unstore(kind.newest(kind.key))
    assert [admin_client.get(url).status_code for url in urls] == [404] * 3


def test_a_file_for_something_deleted_during_the_upload_is_not_kept(kind, admin_client):
    parent, before = kind.parent(admin_client), stored()

    def upload():
        return kind.send(admin_client, parent).status_code

    status, = while_changing(f"DELETE FROM {kind.parents} WHERE id = %s", (_row_id(parent),), upload)
    assert status == 404
    assert stored() == before


def test_a_file_that_cannot_be_recorded_is_not_kept(kind, admin_client):
    parent, before = kind.parent(admin_client), stored()
    fail_writes_to(kind.table)
    with pytest.raises(RaiseException, match="disk full"):
        kind.send(admin_client, parent)
    assert stored() == before


def _image_of(path, body):
    return lambda admin: f"{path}/{ok(agree(admin, "POST", path, json=body(admin)), 201)['id']}/image"


def _category(admin):
    return {"name": f"News {uid()}"}


def _post(admin):
    category = ok(admin.post("/api/blog/categories", json=_category(admin)), 201)["id"]
    return {"category_id": category, "title": "Parks", "body": "Text", "is_published": True}


# Places that hold one file: (where to upload, table, key column)
SLOTS = {
    "logo": (lambda admin: "/api/branding/logo", "site_settings", "city_logo_key"),
    "home picture": (lambda admin: "/api/branding/hero", "site_settings", "hero_image_key"),
    "blog category": (_image_of("/api/blog/categories", _category), "blog_categories", "image_key"),
    "blog post": (_image_of("/api/blog/posts", _post), "blog_posts", "image_key"),
    "notice": (lambda admin: KINDS["notice"].upload.format(KINDS["notice"].parent(admin)), "city_notices", "attachment_key"),
    "records request": (lambda admin: KINDS["records request"].upload.format(_foia(admin)), "public_records_requests", "fulfillment_object_key"),
}


@pytest.fixture(params=SLOTS)
def slot(request, admin_client):
    make, table, key = SLOTS[request.param]
    url = make(admin_client)
    sql("INSERT INTO site_settings (id) VALUES (1) ON CONFLICT DO NOTHING")
    row = sql(f"SELECT max(id) FROM {table}")[0]
    return url, table, key, row


def _upload_picture(client, url):
    """The second of two at once is asked whether it may replace the first."""
    return agree(client, "POST", url, files={"file": ("p.png", picture(), "image/png")}, data={"alt_text": "A park"}).status_code


def test_replacing_a_file_twice_at_once_leaves_one_file(slot, admin_client):
    url, table, key, row = slot
    before = stored()
    held = f"SELECT 1 FROM {table} WHERE id = %s FOR UPDATE", (row,)
    assert while_changing(*held, *[lambda: _upload_picture(admin_client, url)] * 2) == [200, 200]
    assert stored() - before == {sql(f"SELECT {key} FROM {table} WHERE id = %s", row)[0]}


def test_a_picture_that_cannot_be_recorded_is_not_kept(slot, admin_client):
    url, table, *_ = slot
    before = stored()
    fail_writes_to(table)
    with pytest.raises(RaiseException, match="disk full"):
        _upload_picture(admin_client, url)
    assert stored() == before


def test_deleting_a_record_removes_a_file_added_at_the_same_moment(admin_client):
    record = KINDS["record"].parent(admin_client)
    store("records/late.pdf", PDF)
    res, = while_changing("INSERT INTO repository_files (document_id, filename, object_key) VALUES (%s, 'late.pdf', 'records/late.pdf')",
                          (record,), lambda: agree(admin_client, "DELETE", f"/api/records/{record}"))
    assert res.status_code == 200
    assert "records/late.pdf" not in stored()


def test_deleting_a_blog_category_removes_a_picture_added_at_the_same_moment(admin_client):
    category = ok(admin_client.post("/api/blog/categories", json=_category(admin_client)), 201)["id"]
    store("blog/late.png", picture())
    res, = while_changing("UPDATE blog_categories SET image_key = 'blog/late.png' WHERE id = %s",
                          (category,), lambda: agree(admin_client, "DELETE", f"/api/blog/categories/{category}"))
    assert res.status_code == 200
    assert "blog/late.png" not in stored()


def test_a_deletion_that_fails_keeps_the_files(admin_client):
    record = KINDS["record"].parent(admin_client)
    assert KINDS["record"].send(admin_client, record).status_code == 201
    fail_writes_to("repository_documents")
    with pytest.raises(RaiseException, match="disk full"):
        agree(admin_client, "DELETE", f"/api/records/{record}")
    assert KINDS["record"].newest("object_key") in stored()


def test_residents_cannot_add_evidence_without_limit(admin_client, applicant_client):
    from app.modules.complaints.documents import MAX_PUBLIC_COMPLAINT_DOCS

    kind = KINDS["complaint"]
    complaint = _complaint(applicant_client)
    for _ in range(MAX_PUBLIC_COMPLAINT_DOCS - 1):
        assert kind.send(applicant_client, complaint).status_code == 200
    held = "SELECT 1 FROM complaints WHERE id = %s FOR UPDATE", (complaint,)
    both = while_changing(*held, *[lambda: kind.send(applicant_client, complaint).status_code] * 2)
    assert sorted(both) == [200, 429]
    assert kind.send(admin_client, complaint).status_code == 200


def test_a_link_inside_the_file_store_cannot_lead_out_of_it(tmp_path):
    import io

    from app.storage import LocalStorageClient

    client = LocalStorageClient(str(tmp_path / "files"))
    client.put_object("records", "plan.pdf", io.BytesIO(PDF), length=len(PDF))
    (tmp_path / "secret.pdf").write_bytes(PDF)
    (tmp_path / "files" / "records" / "way-out").symlink_to(tmp_path)
    assert client.get_object("records", "plan.pdf").read() == PDF
    with pytest.raises(ValueError, match="Unsafe storage path"):
        client.get_object("records", "way-out/secret.pdf")


def _proof_of_address(client) -> str:
    """Asks to verify an address. Gives the name of the stored proof."""
    ok(client.put("/api/residency/settings", json={
        "enabled": True, "connections": ["owner"], "must_live_there": True, "owner_years": 3, "renter_years": 1}))
    home = ok(client.post("/api/my-account/addresses", json={
        "label": "Home", "line1": "12 Oak Street", "city": "Oakridge", "state": "MN", "zip_code": "55000", "connection": "owner"}), 201)["addresses"][0]["id"]
    ok(client.post(f"/api/my-account/addresses/{home}/verification", data={"proof_kind": "utility_bill", "lives_there": "true"},
                   files={"file": ("bill.pdf", PDF, "application/pdf")}), 201)
    return sql("SELECT proof_file_key FROM address_verifications ORDER BY id DESC")[0]


def _buyers_file(admin) -> str:
    """Reserves a spot and sends a file with the application. Gives the name of the stored file."""
    spots = "/api/calendar/spots"
    made = ok(admin.post(f"{spots}/maps", json={"name": f"Harbor {uid()}"}), 201)["id"]
    [group] = ok(admin.post(f"{spots}/maps/{made}/groups", json={"rows": 1, "cols": 1}), 201)["groups"]
    period = ok(admin.post(f"{spots}/periods", json={
        "name": "Season", "sales_open_at": "2020-03-01T08:00", "starts_at": "2031-04-01T00:00", "ends_at": "2031-10-31T23:59",
        "price_cents": 4000, "map_ids": [made], "pay_later_days": 7}), 201)["id"]
    order = ok(admin.post(f"{spots}/public/orders", json={
        "period_id": period, "spot_ids": [group["spots"][0]["id"]], "name": "Pat", "phone": "651-555-0142"}), 201)
    ok(admin.post(f"{spots}/public/orders/{order['order_number']}/details", data={"payload": "{}"},
                  files={"file": ("proof.pdf", PDF, "application/pdf")}))
    return sql("SELECT attachment_key FROM spot_orders ORDER BY id DESC")[0]


def test_every_file_of_a_city_is_kept_under_its_own_name(api_app, test_storage_dir, monkeypatch):
    from app import city_modules, tenancy

    def files():
        return {p.relative_to(test_storage_dir).as_posix() for p in test_storage_dir.rglob("*") if p.is_file()}

    before = files()
    with another_city(monkeypatch) as (slug, schema), tenancy.tenant_context(slug, schema):
        admin = sign_up("admin", client=browser(**{"X-Tenant-Slug": slug}))
        sql("INSERT INTO site_settings (id) VALUES (1) ON CONFLICT DO NOTHING")
        for kind in KINDS.values():
            assert kind.send(admin, kind.parent(admin)).status_code in (200, 201)
            assert kind.newest(kind.key).startswith(f"tenants/{slug}/")
        for make, table, key in SLOTS.values():
            assert _upload_picture(admin, make(admin)) == 200
            assert sql(f"SELECT {key} FROM {table} ORDER BY id DESC LIMIT 1")[0].startswith(f"tenants/{slug}/")
        assert _proof_of_address(admin).startswith(f"tenants/{slug}/")
        city_modules.change("give", "spots", slug)
        assert _buyers_file(admin).startswith(f"tenants/{slug}/")
        section = _section(admin)
        image = ok(admin.post(f"/api/codification/sections/{section}/images", files={"file": ("p.png", picture(), "image/png")}))
        assert admin.get(image["url"]).status_code == 200
    new = files() - before
    assert len(new) > len(KINDS)
    assert all(f"/tenants/{slug}/" in f"/{name}" for name in new), new


@pytest.mark.parametrize(("declared", "data", "inline"), [
    ("image/jpeg", b"\xff\xd8\xff picture", True), ("image/jpeg", PAGE, False), ("image/png", b"\xff\xd8\xff picture", False),
    ("image/gif", b"GIF89a picture", True), ("image/gif", PAGE, False), ("image/png", b"GIF89a picture", False),
    ("image/webp", b"RIFF0000WEBP", True), ("image/webp", PAGE, False), ("image/png", b"RIFF0000WEBP", False),
])
def test_a_picture_opens_in_the_browser_only_as_what_it_is(declared, data, inline):
    from app.storage.file_types import safe_inline_media_type

    expected = (declared, "inline") if inline else ("application/octet-stream", "attachment")
    assert safe_inline_media_type(data, declared) == expected


@pytest.mark.parametrize("data", [b"not a picture at all", b"RIFF0000WAVEfmt ", b"0000 000WEBPfmt "])
def test_a_file_that_is_not_webp_is_refused_as_one(data):
    from app.storage.file_types import COMPLAINT_FILE, validate_document_upload
    from fastapi import HTTPException

    with pytest.raises(HTTPException):
        validate_document_upload("photo.webp", data, kind=COMPLAINT_FILE)
    assert validate_document_upload("photo.webp", picture_of("WEBP"), kind=COMPLAINT_FILE) == "image/webp"
