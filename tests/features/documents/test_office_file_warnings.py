"""Under the advisory setting a Word file on a record or a notice is accepted, and staff are told what is wrong with it."""

import pytest

from tests.support.office import word
from tests.support.payments import clerk, ok, sql
from tests.support.questions import agree


def attach(client, url, raw):
    return ok(client.post(url, files={"file": ("plan.docx", raw, "application/octet-stream")}), 201 if "/records/" in url else 200)


@pytest.fixture(autouse=True)
def advisory():
    sql("UPDATE pdf_accessibility_settings SET publish_policy = 'advisory'")


def record_file(client, raw: bytes) -> str:
    record = ok(agree(client, "POST", "/api/records", json={"title": "Paving", "category": "Contract"}), 201)
    stored = attach(client, f"/api/records/{record['id']}/files", raw)
    return f"/api/records/files/{stored['files'][0]['id']}/accessibility"


def notice_file(client, raw: bytes) -> str:
    notice = ok(agree(client, "POST", "/api/notices", json={"title": "Paving", "category": "news"}), 201)
    attach(client, f"/api/notices/{notice['id']}/attachment", raw)
    return f"/api/notices/{notice['id']}/attachment/accessibility"


@pytest.mark.parametrize("add", [record_file, notice_file])
def test_staff_are_told_what_is_wrong_with_a_word_file(admin_client, add):
    assert any("title" in p for p in ok(admin_client.get(add(admin_client, word(title=""))))["problems"])


@pytest.mark.parametrize(("add", "permission"), [(record_file, "records.view"), (notice_file, "notices.manage")])
def test_only_the_staff_for_the_file_may_ask(admin_client, add, permission):
    url = add(admin_client, word())
    ok(clerk(permission).get(url))
    assert clerk("complaints.manage").get(url).status_code == 403


def test_a_notice_without_a_file_has_nothing_to_check(admin_client):
    notice = ok(agree(admin_client, "POST", "/api/notices", json={"title": "Paving", "category": "news"}), 201)
    assert admin_client.get(f"/api/notices/{notice['id']}/attachment/accessibility").status_code == 404
