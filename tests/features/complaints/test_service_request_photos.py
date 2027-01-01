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

"""A resident may send one picture with a 311 request. Only staff see it."""
import io

import pytest
from PIL import Image

from app.limits import rate_limit
from tests.support.payments import ok, sql
from tests.support.platform import picture, sign_up, stored
from tests.support.questions import agree

PHOTO = "/api/complaints/work-orders/public/photo"
ORDERS = "/api/complaints/work-orders"
EIGHT_MB = 8 * 1024 * 1024


def request_sent(client) -> dict:
    return ok(client.post(f"{ORDERS}/public", json={"description": "Branch down", "location": "Oak Trail"}), 201)


def send(client, number, raw=None, name="branch.png"):
    return client.post(PHOTO, data={"work_order_number": number}, files={"file": (name, raw or picture(), "image/png")})


def listed(admin) -> dict:
    return ok(admin.get(ORDERS))[0]


def test_staff_and_nobody_else_see_the_photo_sent_with_a_request(admin_client, anon_client):
    order = request_sent(anon_client)
    assert listed(admin_client)["has_photo"] is False
    assert admin_client.get(f"{ORDERS}/{order['id']}/photo").status_code == 404
    assert ok(send(anon_client, order["work_order_number"].lower()), 201) == {"added": True}
    assert listed(admin_client)["has_photo"] is True
    shown = admin_client.get(f"{ORDERS}/{order['id']}/photo")
    assert (shown.status_code, shown.headers["content-type"]) == (200, "image/png")
    assert Image.open(io.BytesIO(shown.content)).size == (8, 8)
    assert anon_client.get(f"{ORDERS}/{order['id']}/photo").status_code == 401
    assert sign_up().get(f"{ORDERS}/{order['id']}/photo").status_code == 403


def test_where_and_with_what_it_was_taken_is_not_kept(admin_client, anon_client):
    exif = Image.Exif()
    exif[271] = "SecretCamera"
    raw = io.BytesIO()
    Image.new("RGB", (8, 4)).save(raw, format="JPEG", exif=exif.tobytes())
    order = request_sent(anon_client)
    ok(send(anon_client, order["work_order_number"], raw.getvalue(), "branch.jpg"), 201)
    assert b"SecretCamera" not in admin_client.get(f"{ORDERS}/{order['id']}/photo").content


def test_only_the_first_photo_of_a_request_just_sent_is_taken(admin_client, anon_client):
    number = request_sent(anon_client)["work_order_number"]
    ok(send(anon_client, number), 201)
    kept = stored()
    assert send(anon_client, number).status_code == 409
    assert stored() == kept


def test_a_photo_goes_to_the_request_it_names_and_no_other(admin_client, anon_client):
    other = request_sent(anon_client)
    named = request_sent(anon_client)
    ok(send(anon_client, named["work_order_number"]), 201)
    assert {o["id"]: o["has_photo"] for o in ok(admin_client.get(ORDERS))} == {other["id"]: False, named["id"]: True}


@pytest.mark.parametrize(("minutes", "answer"), [(59, 201), (61, 409)])
def test_a_photo_can_be_added_for_an_hour(anon_client, minutes, answer):
    number = request_sent(anon_client)["work_order_number"]
    sql("UPDATE public_works_orders SET created_at = now() - make_interval(mins => %s)", minutes)
    assert send(anon_client, number).status_code == answer


def test_it_takes_the_number_of_the_request_and_a_picture(anon_client):
    number = request_sent(anon_client)["work_order_number"]
    assert send(anon_client, "WO-2026-0001-AAAAAAAA").status_code == 404
    assert send(anon_client, number, b"%PDF-1.4\n%%EOF", "note.pdf").status_code == 400
    assert send(anon_client, number, b"not a picture").status_code == 400
    heic = send(anon_client, number, b"\0\0\0\x18ftypheic\0\0\0\0", "branch.heic")
    assert (heic.status_code, "JPEG" in heic.json()["detail"]) == (400, True), heic.text


@pytest.mark.parametrize(("size", "answer"), [(EIGHT_MB, 201), (EIGHT_MB + 1, 413)])
def test_a_photo_may_be_eight_megabytes(anon_client, size, answer):
    number = request_sent(anon_client)["work_order_number"]
    raw = picture()
    assert send(anon_client, number, raw + b"\0" * (size - len(raw))).status_code == answer


def test_deleting_the_order_deletes_its_photo(admin_client, anon_client):
    before = stored()
    order = request_sent(anon_client)
    ok(send(anon_client, order["work_order_number"]), 201)
    assert len(stored() - before) == 1
    ok(agree(admin_client, "DELETE", f"{ORDERS}/{order['id']}"))
    assert stored() == before


def test_photos_are_limited_for_each_address():
    assert rate_limit.match_rate_limit_rule("POST", PHOTO) == (PHOTO, 15, 60)


def test_a_photo_that_cannot_be_added_is_never_opened(anon_client, monkeypatch):
    from app.processes import picture_process

    number = request_sent(anon_client)["work_order_number"]
    ok(send(anon_client, number), 201)
    request_sent(anon_client)  # still without a photo, which must not matter
    monkeypatch.setattr(picture_process, "run_limited", lambda *_, **__: pytest.fail("the picture was opened"))
    assert send(anon_client, number).status_code == 409


def test_one_visitor_sends_only_so_many_photos_a_day(anon_client, monkeypatch):
    from app.limits import rate_limit
    from app.modules.complaints import work_orders

    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    monkeypatch.setattr(work_orders, "_MAX_PHOTOS_PER_VISITOR", 2)
    rate_limit.rate_limiter.reset()
    try:
        numbers = [request_sent(anon_client)["work_order_number"] for _ in range(3)]
        assert [send(anon_client, n).status_code for n in numbers] == [201, 201, 429]
    finally:
        rate_limit.rate_limiter.reset()
