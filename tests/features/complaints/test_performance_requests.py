"""The public performance page counts 311 requests beside code cases."""
import pytest

from tests.support.payments import ok, sql


def _request(client, category):
    return ok(client.post("/api/complaints/work-orders/public", json={"category": category, "description": "Please fix it"}), 201)


def _figures(client):
    found = ok(client.get("/api/public/performance"))
    by_category = {
        c["category"]: (c["total_cases"], c["resolved_cases"], c["avg_resolution_days"]) for c in found["complaints_by_category"]
    }
    return by_category, found["summary"]["complaints_avg_resolution_days"]


def _finish(category_number, status, days):
    sql(
        "UPDATE public_works_orders SET status = %s, created_at = now() - make_interval(days => %s), completed_at = now(), "
        "updated_at = now() WHERE work_order_number = %s", status, days, category_number,
    )


def test_requests_are_counted_with_the_time_it_took_to_finish_them(admin_client, anon_client):
    done = _request(anon_client, "Streetlight")["work_order_number"]
    _request(anon_client, "streetlight ")
    called_off = _request(anon_client, "Streetlight")["work_order_number"]
    other = _request(anon_client, "Pat Doe 555-0100")["work_order_number"]
    _finish(done, "completed", 4)
    _finish(called_off, "cancelled", 9)
    _finish(other, "completed", 2)
    ok(anon_client.post("/api/complaints/public", json={"conduct_description": "Tall grass"}))
    sql("UPDATE complaints SET status = 'resolved', created_at = now() - interval '6 days', resolved_at = now()")

    by_category, average = _figures(anon_client)

    assert by_category == {"Streetlight": (2, 1, 4.0), "Other": (1, 1, 2.0), "General 311 / Code": (1, 1, 6.0)}
    assert average == 4.0


def test_requests_are_left_out_while_311_is_switched_off(admin_client, anon_client):
    _request(anon_client, "Streetlight")
    ok(admin_client.patch("/api/modules/admin/complaints", json={"features": {"work_orders": False}}))

    assert _figures(anon_client) == ({}, None)


@pytest.mark.parametrize("category", ["Pothole / Street", "Water / Sewer", "Snow / Brush", "Parks / Facilities", "Tree / Parks"])
def test_each_category_offered_keeps_its_name(admin_client, anon_client, category):
    _request(anon_client, category)

    assert _figures(anon_client)[0] == {category: (1, 0, None)}


def test_the_download_has_only_what_the_page_may_show(anon_client, monkeypatch):
    from app import search

    whole = search._build_performance_metrics
    monkeypatch.setattr(search, "_build_performance_metrics", lambda: whole() | {"staff_notes": "private"})
    shown, saved = (ok(anon_client.get("/api/public/performance", params={"download": n})) for n in (0, 1))
    assert "staff_notes" not in saved
    assert {**saved, "generated_at": ""} == {**shown, "generated_at": ""}
