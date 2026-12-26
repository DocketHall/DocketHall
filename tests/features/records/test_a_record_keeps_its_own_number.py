
"""A record's own number does not count against it."""

from app.db import pool
from app.modules.records.queries import number_in_use
from tests.support.payments import ok, sql


def add(admin, number):
    return ok(admin.post("/api/records", json={"title": "Lease", "doc_number": number}), 201)["id"]


def test_the_number_of_the_record_being_changed_is_free_to_it(admin_client):
    record = add(admin_client, "C-100")
    with pool.connection() as conn:
        assert number_in_use(conn, "c-100")
        assert not number_in_use(conn, "c-100", but_record=record)


def test_records_that_already_share_a_number_can_still_be_edited(admin_client):
    add(admin_client, "C-100")
    other = add(admin_client, "C-101")
    sql("UPDATE repository_documents SET doc_number = 'C-100' WHERE id = %s RETURNING id", other)
    ok(admin_client.patch(f"/api/records/{other}", json={"doc_number": "C-100", "title": "Renamed"}))
