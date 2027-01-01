"""A file that storage will not delete stays on a list until it is gone, and nobody is told that it is gone before then."""

import io

import pytest

from app import background, storage
from app.accounts import residency_routes
from app.storage import document_bucket, document_storage, staged_object
from tests.support.backup import store
from tests.support.payments import ok, sql, uid
from tests.support.pdf_files import small_pdf
from tests.support.questions import agree
from tests.support.website import picture

ADDRESSES = "/api/my-account/addresses"
RESIDENCY = "/api/residency"
HOME = {"label": "Home", "line1": "12 Oak Street", "city": "Oakridge", "state": "MN", "zip_code": "55000", "connection": "owner"}


@pytest.fixture()
def broken(monkeypatch):
    """Storage refuses every deletion, until the returned function is called."""
    patch = pytest.MonkeyPatch()

    def refuse(*_):
        raise OSError("storage down")

    patch.setattr(storage.TenantStorage, "remove_object", refuse)
    yield patch.undo
    patch.undo()


def is_stored(key) -> bool:
    try:
        document_storage().get_object(document_bucket(), key).close()
    except FileNotFoundError:
        return False
    return True


def waiting(admin) -> list[str]:
    return [row["key"] for row in ok(admin.get("/api/backup/storage"))["waiting_removals"]]


def try_again() -> None:
    sql("UPDATE storage_removals SET next_attempt_at = now()")
    background.run_minute_jobs_for_all_tenants()


def test_a_file_that_cannot_be_deleted_is_listed_and_tried_again(admin_client, broken):
    album = ok(admin_client.post("/api/gallery/albums", json={"title": "Parks"}), 201)["id"]
    photo = ok(admin_client.post(f"/api/gallery/albums/{album}/photos", data={"alt_text": "A park"},
                                 files={"file": ("p.png", picture(), "image/png")}), 201)["id"]
    key = sql("SELECT object_key FROM photo_items WHERE id = %s", photo)[0]
    ok(admin_client.delete(f"/api/gallery/photos/{photo}"))
    assert waiting(admin_client) == [key]

    try_again()
    assert sql("SELECT attempts, last_error FROM storage_removals") == (1, "OSError: storage down")
    assert sql("SELECT next_attempt_at > now() FROM storage_removals") == (True,), "It waits before the next try"

    broken()
    try_again()
    assert waiting(admin_client) == [] and not is_stored(key)


def test_deleting_an_album_queues_its_photos(admin_client, broken):
    album = ok(admin_client.post("/api/gallery/albums", json={"title": "Parks"}), 201)["id"]
    ok(admin_client.post(f"/api/gallery/albums/{album}/photos", data={"alt_text": "A park"},
                         files={"file": ("p.png", picture(), "image/png")}), 201)
    ok(admin_client.delete(f"/api/gallery/albums/{album}"))
    assert len(waiting(admin_client)) == 1


def test_deleting_a_records_request_queues_its_file(admin_client, broken):
    number = ok(admin_client.post("/api/records/requests/public", json={
        "requester_name": "Pat", "requester_email": "pat@example.com", "subject": "Minutes", "description": "Minutes"}), 201)["request_number"]
    request_id = ok(admin_client.get("/api/records/requests", params={"q": number}))[0]["id"]
    key = store(f"records/{uid()}.txt", b"records")
    sql("UPDATE public_records_requests SET fulfillment_object_key = %s WHERE id = %s", key, request_id)
    ok(agree(admin_client, "DELETE", f"/api/records/requests/{request_id}"))
    assert waiting(admin_client) == [key]


def test_deleting_a_notice_queues_its_attachment(admin_client, broken):
    notice = ok(agree(admin_client, "POST", "/api/notices", json={"title": "Bid", "category": "bid"}), 201)["id"]
    key = store(f"notices/{uid()}.pdf", b"%PDF-1.4")
    sql("UPDATE city_notices SET attachment_key = %s WHERE id = %s", key, notice)
    ok(agree(admin_client, "DELETE", f"/api/notices/{notice}"))
    assert waiting(admin_client) == [key]


def test_an_upload_that_is_undone_queues_a_file_it_cannot_remove(admin_client, broken):
    key = f"records/{uid()}.txt"
    with pytest.raises(RuntimeError), staged_object(document_storage(), document_bucket(), key, io.BytesIO(b"x"), length=1):
        raise RuntimeError("the record could not be saved")
    assert waiting(admin_client) == [key]


def test_a_file_that_a_record_names_again_is_kept(admin_client):
    """As after a restore, which brings back a record and its file."""
    key = store(f"address-proofs/{uid()}.pdf", b"proof")
    sql("UPDATE site_settings SET city_logo_key = %s WHERE id = 1", key)
    sql("INSERT INTO storage_removals (object_key) VALUES (%s)", key)
    try_again()
    assert is_stored(key) and waiting(admin_client) == []


def test_a_web_version_does_not_keep_a_removed_file(admin_client):
    key = store(f"notices/{uid()}.pdf", b"%PDF-1.4")
    sql("INSERT INTO accessible_html_companions (source_type, source_id, source_object_key, html_content) VALUES ('notice', 1, %s, '')", key)
    sql("INSERT INTO storage_removals (object_key) VALUES (%s)", key)
    try_again()
    assert not is_stored(key) and waiting(admin_client) == []


def test_purging_takes_a_file_off_the_list(admin_client):
    key = store(f"records/{uid()}.txt", b"x")
    sql("INSERT INTO storage_removals (object_key) VALUES (%s)", key)
    ok(agree(admin_client, "DELETE", "/api/backup/storage/object", params={"key": key}))
    assert waiting(admin_client) == []


@pytest.mark.parametrize("decision, body", [("approve", {"proof_kind": "utility_bill"}), ("decline", {"reason": "Too old"})])
def test_the_resident_is_not_told_that_proof_is_gone_while_it_is_still_stored(admin_client, monkeypatch, broken, decision, body):
    sent = []
    monkeypatch.setattr(residency_routes, "send_direct_email", lambda to, subject, text, **_: sent.append(text))
    ok(admin_client.put(f"{RESIDENCY}/settings", json={
        "enabled": True, "connections": ["owner"], "must_live_there": True, "owner_years": 3, "renter_years": 1}))
    sql("UPDATE users SET email = 'pat@example.com' WHERE username = 'admin'")
    home = ok(admin_client.post(ADDRESSES, json=HOME), 201)["addresses"][-1]["id"]
    ok(admin_client.post(f"{ADDRESSES}/{home}/verification", data={"proof_kind": "utility_bill", "lives_there": "true"},
                         files={"file": ("bill.pdf", small_pdf("a water bill"), "application/pdf")}), 201)
    request_id, key = sql("SELECT id, proof_file_key FROM address_verifications")

    ok(agree(admin_client, "POST", f"{RESIDENCY}/requests/{request_id}/{decision}", json=body))
    assert is_stored(key) and waiting(admin_client) == [key]
    [text] = sent
    assert "is now being deleted" in text and "has been deleted" not in text
