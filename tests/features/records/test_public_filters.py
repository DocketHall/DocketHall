"""The public list offers every category and year that has a record residents may see, and no others."""

from tests.support.payments import ok, sql
from tests.support.questions import agree

FILTERS = "/api/records/public/filters"


def make(admin, title, **fields):
    return ok(agree(admin, "POST", "/api/records", json={"title": title, "is_public": True, **fields}), 201)["id"]


def test_the_choices_come_from_every_public_record(admin_client, anon_client):
    make(admin_client, "Budget", category="Staff Report", effective_date="2011-03-01")
    make(admin_client, "Lease", category="agreement", effective_date="2024-05-01")
    make(admin_client, "Lease again", category="Contract", effective_date="2024-06-01")
    undated = make(admin_client, "Undated", category="Contract")
    sql("UPDATE repository_documents SET created_at = '2019-07-01T12:00:00Z' WHERE id = %s", undated)
    make(admin_client, "Secret", category="Personnel", effective_date="2001-01-01", is_public=False)
    make(admin_client, "Lapsed", category="Easement", effective_date="2002-01-01",
         expiration_date="2002-12-31", auto_unpublish_on_expire=True)
    assert ok(anon_client.get(FILTERS)) == {
        "categories": ["agreement", "Contract", "Staff Report"], "years": ["2024", "2011", "Undated"]}


def test_a_date_that_is_not_a_date_gives_no_year(admin_client, anon_client):
    record = make(admin_client, "Odd", category="Policy")
    sql("UPDATE repository_documents SET effective_date = 'May 2020', category = '' WHERE id = %s", record)
    assert ok(anon_client.get(FILTERS)) == {"categories": [], "years": []}


def test_a_long_category_can_be_chosen(admin_client, anon_client):
    category = "Interlocal cooperation agreement " * 3
    make(admin_client, "Shared plow", category=category.strip())
    listed = ok(anon_client.get("/api/records/public", params={"category": category.strip()}))
    assert [r["title"] for r in listed] == ["Shared plow"]
