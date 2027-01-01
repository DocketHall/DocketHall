"""A change or a look-up reaches the public record, file or request it names, and no other."""

import pytest

from app.db import pool
from app.modules.records import queries
from tests.support.rows import add_row, column


def call(function, *args, **kwargs):
    with pool.connection() as conn:
        return function(conn, *args, **kwargs)


@pytest.fixture()
def records(api_client):
    """Two public records, each with a file."""
    made = [add_row("repository_documents", title=f"Record {n}", doc_number=f"R-{n}", category=f"Kind {n}", is_public=True) for n in range(2)]
    for n, record in enumerate(made):
        add_row("repository_files", document_id=record, filename=f"{n}.pdf", object_key=f"key-{n}")
    return made


@pytest.fixture()
def requests(api_client):
    """Two requests, both answered."""
    return [add_row("public_records_requests", request_number=f"PRR-{n}", requester_name="Pat", subject=f"Subject {n}", status="ready",
                    fulfillment_object_key=f"key-{n}", fulfillment_filename=f"{n}.pdf") for n in range(2)]


def test_each_record_and_its_files_are_found_by_their_own_numbers(records):
    files = column("repository_files", "id")
    assert [call(queries.find_record, n)["title"] for n in records] == ["Record 0", "Record 1"]
    assert [call(queries.lock_record, n)["title"] for n in records] == ["Record 0", "Record 1"]
    assert [call(queries.share_lock_record, n)["id"] for n in records] == records
    assert [[row["filename"] for row in call(queries.files_of_records, [n])] for n in records] == [["0.pdf"], ["1.pdf"]]
    assert [[row["object_key"] for row in call(queries.stored_files_of, n)] for n in records] == [["key-0"], ["key-1"]]
    for find in (queries.find_file, queries.find_public_file):
        assert [call(find, n)["filename"] for n in files] == ["0.pdf", "1.pdf"]


def test_a_file_is_deleted_only_from_its_own_record(records):
    first, second = column("repository_files", "id")
    beside = add_row("repository_files", document_id=records[0], filename="beside.pdf", object_key="key-2")
    assert call(queries.delete_file_row, records[0], second) is None
    assert call(queries.delete_file_row, records[0], first)["filename"] == "0.pdf"
    assert column("repository_files", "id") == [second, beside]


def test_deleting_a_record_leaves_the_others(records):
    call(queries.delete_record_row, records[1])
    assert column("repository_documents", "id") == records[:1]


def test_each_request_is_found_by_its_own_number(requests):
    assert [call(queries.find_request, n)["fulfillment_filename"] for n in requests] == ["0.pdf", "1.pdf"]
    assert [call(queries.lock_request, n)["fulfillment_filename"] for n in requests] == ["0.pdf", "1.pdf"]
    assert [call(queries.find_request_by_number, number)["id"] for number in ("PRR-0", "PRR-1")] == requests


def test_the_answer_to_one_request_is_not_given_to_another(requests):
    assert call(queries.save_request_file, requests[1], "new", "new.pdf")["id"] == requests[1]
    assert column("public_records_requests", "fulfillment_filename") == ["0.pdf", "new.pdf"]


def test_deleting_a_request_leaves_the_others(requests):
    assert call(queries.delete_request_row, requests[1])["request_number"] == "PRR-1"
    assert column("public_records_requests", "id") == requests[:1]


def test_only_finished_requests_that_are_old_enough_are_deleted(requests):
    call(queries.delete_old_requests, 3)
    assert column("public_records_requests", "id") == requests
    with pool.connection() as conn:
        conn.execute("UPDATE public_records_requests SET status = 'fulfilled', updated_at = CASE WHEN id = %s THEN now() ELSE '2001-01-01' END", requests[:1])
    still_open = add_row("public_records_requests", request_number="PRR-2", requester_name="Pat", subject="Roads", updated_at="2001-01-01")
    assert call(queries.delete_old_requests, 3) == (1, ["key-1"])
    assert column("public_records_requests", "id") == [requests[0], still_open]


def test_only_categories_with_a_name_are_offered(records):
    add_row("repository_documents", title="Without a category", category="")
    assert call(queries.record_categories) == ["Kind 0", "Kind 1"]
