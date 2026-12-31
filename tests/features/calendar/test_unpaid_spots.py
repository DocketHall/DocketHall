"""Spots that nobody has paid for: how many one buyer may hold, who keeps them for days, and what staff take back."""

import json
import re
from urllib.parse import parse_qs, urlsplit

import pytest

from app.limits import rate_limit
from app.payments import stripe_api
from tests.support.accounts import token_browser
from tests.support.complaints import audits
from tests.support.integrations import staff, stored
from tests.support.outbox import mail_settings
from tests.support.payments import ok, sql, uid
from tests.support.pdf_files import small_pdf
from tests.support.permits import sign_up
from tests.support.questions import agree

SPOTS = "/api/calendar/spots"
ORDERS = f"{SPOTS}/public/orders"


@pytest.fixture(autouse=True)
def _card_payments(monkeypatch):
    monkeypatch.setattr(stripe_api, "get_active_stripe_secrets", lambda: ("sk_test_1", "whsec_spots", "usd"))


@pytest.fixture()
def rack(admin_client):
    """A period with 80 spots that may be paid for later. Returns its id and the spots' ids."""
    made = ok(admin_client.post(f"{SPOTS}/maps", json={"name": f"Harbor {uid()}"}), 201)["id"]
    layout = ok(admin_client.post(f"{SPOTS}/maps/{made}/groups", json={"rows": 8, "cols": 10}), 201)
    period = ok(admin_client.post(f"{SPOTS}/periods", json={
        "name": "Season", "sales_open_at": "2020-03-01T08:00", "starts_at": "2031-04-01T00:00", "ends_at": "2031-10-31T23:59",
        "price_cents": 4000, "map_ids": [made], "pay_later_days": 7}), 201)["id"]
    return period, [s["id"] for s in layout["groups"][0]["spots"]]


@pytest.fixture()
def mail(monkeypatch):
    """Working mail. Returns a reader of the (address, subject, body) of what waits to be sent."""
    from app.credentials.crypto import decrypt_secret
    from app.db import pool

    monkeypatch.setenv("APP_BASE_URL", "https://city.example")
    mail_settings()

    def waiting():
        with pool.connection() as conn:
            found = conn.execute("SELECT payload FROM core_outbox WHERE kind = 'email' ORDER BY id").fetchall()
        return [(m["to"][0], m["subject"], m["body"]) for m in (json.loads(decrypt_secret(r["payload"])) for r in found)]

    return waiting


@pytest.fixture()
def limited(monkeypatch):
    """Limits on, with nothing counted yet."""
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    rate_limit.rate_limiter.reset()
    yield
    rate_limit.rate_limiter.reset()


def hold(client, period, spots, email=""):
    return client.post(ORDERS, json={"period_id": period, "spot_ids": spots, "name": "Pat", "email": email or f"{uid()}@example.com"})


def apply(client, order, *, file=False):
    return ok(client.post(
        f"{ORDERS}/{order['order_number']}/details", data={"payload": "{}"},
        files={"file": ("proof.pdf", small_pdf("proof"), "application/pdf")} if file else None))


def pay_later(client, order):
    return client.post(f"{ORDERS}/{order['order_number']}/pay-later")


def ready(client, period, spots, email="", *, file=False):
    """An order whose application is filled in."""
    order = ok(hold(client, period, spots, email), 201)
    apply(client, order, file=file)
    return order


def link_in(message):
    return re.search(r"https://city\.example(/api/calendar/spots/public/confirm\?token=\S+)", message[2]).group(1)


def order_row(order):
    return sql("SELECT status, client_key, attachment_key FROM spot_orders WHERE id = %s", order["id"])


def run_out(order, ago):
    sql("UPDATE spot_orders SET hold_expires_at = now() - %s::interval WHERE id = %s", ago, order["id"])


# ------------------------------------------------------------------ how many spots one buyer may hold


def test_an_online_order_has_at_most_ten_spots_and_staff_may_record_more(admin_client, anon_client, rack):
    period, spots = rack
    refused = hold(anon_client, period, spots[:11])
    assert (refused.status_code, "at most 10 spots" in refused.json()["detail"]) == (400, True)
    ok(hold(anon_client, period, spots[:10]), 201)
    sold = ok(admin_client.post(f"{SPOTS}/orders", json={
        "period_id": period, "spot_ids": spots[10:30], "name": "Sailing club", "payment_method": "cash", "application_received": True}), 201)
    assert len(sold["bookings"]) == 20


def test_one_address_cannot_hold_the_whole_sale(anon_client, rack, limited):
    period, spots = rack
    orders = [ok(hold(anon_client, period, spots[n:n + 10]), 201) for n in range(0, 60, 10)]
    refused = hold(anon_client, period, spots[60:61])
    assert (refused.status_code, "your internet connection" in refused.json()["detail"]) == (429, True)
    ok(anon_client.delete(f"{ORDERS}/{orders[0]['order_number']}"))
    ok(hold(anon_client, period, spots[60:70]), 201)


def test_paid_spots_and_run_out_holds_do_not_count(admin_client, anon_client, rack, limited):
    period, spots = rack
    orders = [ready(anon_client, period, spots[n:n + 10]) for n in range(0, 60, 10)]
    ok(pay_later(anon_client, orders[0]))
    ok(admin_client.post(f"{SPOTS}/orders/{orders[0]['id']}/payment", json={"payment_ref": "9"}))
    ok(hold(anon_client, period, spots[60:70]), 201)
    assert hold(anon_client, period, spots[70:71]).status_code == 429
    run_out(orders[1], "1 minute")
    ok(hold(anon_client, period, spots[70:80]), 201)
    assert [order_row(o)[1] for o in orders[:2]] == ["", ""]


def test_plus_addresses_are_one_mailbox(anon_client, rack):
    period, spots = rack
    for n, email in enumerate(("pat@example.com", "pat+1@example.com", "PAT+two@example.com")):
        ok(hold(anon_client, period, [spots[n]], email), 201)
    assert hold(anon_client, period, [spots[3]], "pat+3@example.com").status_code == 429
    ok(hold(anon_client, period, [spots[3]], "sam+3@example.com"), 201)


# ------------------------------------------------------------------ asking for more time


def extend(client, order):
    return client.post(f"{ORDERS}/{order['order_number']}/extend")


def minutes_held(order):
    """From when the spots were chosen to when they go back on sale."""
    return round(sql("SELECT EXTRACT(EPOCH FROM hold_expires_at - created_at) / 60 FROM spot_orders WHERE id = %s", order["id"])[0])


def chosen(order, ago):
    """Pretend the spots were chosen this long ago and have one minute left."""
    sql("UPDATE spot_orders SET created_at = now() - %s::interval, hold_expires_at = now() + interval '1 minute' WHERE id = %s", ago, order["id"])


def test_a_buyer_may_ask_for_more_time_until_two_hours_after_choosing(anon_client, rack):
    period, spots = rack
    order = ok(hold(anon_client, period, [spots[0]]), 201)
    assert (order["can_extend_hold"], 590 < order["hold_seconds_left"] <= 600) == (True, True)
    chosen(order, "9 minutes")
    longer = ok(extend(anon_client, order))
    assert (minutes_held(order), longer["can_extend_hold"], 590 < longer["hold_seconds_left"] <= 600) == (19, True, True)
    chosen(order, "115 minutes")
    last = ok(extend(anon_client, order))
    assert (minutes_held(order), last["can_extend_hold"]) == (120, False)
    refused = extend(anon_client, order)
    assert (refused.status_code, "any longer" in refused.json()["detail"], minutes_held(order)) == (409, True, 120)


def test_asking_for_more_time_never_shortens_a_hold(anon_client, rack):
    period, spots = rack
    order = ok(hold(anon_client, period, [spots[0]]), 201)
    sql("UPDATE spot_orders SET hold_expires_at = created_at + interval '33 minutes' WHERE id = %s", order["id"])
    ok(extend(anon_client, order))
    assert minutes_held(order) == 33


def test_spots_that_ran_out_or_were_released_or_promised_get_no_more_time(anon_client, rack):
    period, spots = rack
    ran_out, released, promised = (ready(anon_client, period, [spots[n]]) for n in range(3))
    run_out(ran_out, "1 minute")
    ok(anon_client.delete(f"{ORDERS}/{released['order_number']}"))
    ok(pay_later(anon_client, promised))
    assert [extend(anon_client, o).status_code for o in (ran_out, released, promised)] == [409, 409, 409]
    ok(hold(anon_client, period, [spots[0]]), 201)


def test_more_time_also_keeps_the_emailed_link_working(anon_client, rack, mail):
    period, spots = rack
    order = ready(anon_client, period, [spots[0]])
    ok(pay_later(anon_client, order))
    chosen(order, "29 minutes")
    ok(extend(anon_client, order))
    assert minutes_held(order) == 59
    assert anon_client.post(link_in(mail()[-1])).status_code == 200
    assert order_row(order)[0] == "awaiting_payment"


def test_sending_the_application_leaves_time_to_check_the_order(anon_client, rack):
    period, spots = rack
    order = ok(hold(anon_client, period, [spots[0]]), 201)
    chosen(order, "9 minutes")
    apply(anon_client, order)
    assert minutes_held(order) == 14
    chosen(order, "118 minutes")
    apply(anon_client, order)
    assert minutes_held(order) == 120


# ------------------------------------------------------------------ reaching the buyer


def test_a_buyer_can_be_reached_by_email_or_phone(anon_client, rack):
    period, spots = rack
    asked = {"period_id": period, "spot_ids": [spots[0]], "name": "Pat"}
    refused = anon_client.post(ORDERS, json=asked)
    assert (refused.status_code, [d["loc"][-1] for d in refused.json()["detail"]]) == (400, ["email", "phone"])
    for wrong in ({"phone": "call me"}, {"email": "pat@example.com", "phone": "x"}):
        refused = anon_client.post(ORDERS, json={**asked, **wrong})
        assert (refused.status_code, refused.json()["detail"][0]["loc"][-1]) == (422, "phone")
    order = ok(anon_client.post(ORDERS, json={**asked, "phone": " 651-555-0100 ext 4 "}), 201)
    apply(anon_client, order)
    # This city sends no mail, so there is no link to open.
    assert ok(pay_later(anon_client, order))["status"] == "awaiting_payment"


def test_paying_later_needs_an_email_address_where_a_link_is_emailed(admin_client, anon_client, rack, mail):
    period, spots = rack
    asked = {"period_id": period, "spot_ids": [spots[0]], "name": "Pat", "phone": "651-555-0100"}

    def needed():
        return [p["email_required"] for p in ok(anon_client.get(f"{SPOTS}/public"))["periods"] if p["id"] == period]

    refused = anon_client.post(ORDERS, json=asked)
    assert (refused.status_code, refused.json()["detail"][0]["loc"][-1], needed()) == (400, "email", [True])
    sql("UPDATE spot_periods SET pay_later_days = 0 WHERE id = %s", period)
    order = ok(anon_client.post(ORDERS, json=asked), 201)
    assert needed() == [False]
    # Paying later was turned on after the spots were chosen.
    sql("UPDATE spot_periods SET pay_later_days = 7 WHERE id = %s", period)
    apply(anon_client, order)
    refused = pay_later(anon_client, order)
    assert (refused.status_code, "email address" in refused.json()["detail"]) == (400, True)
    assert order_row(order)[0] == "held"


def test_one_phone_number_has_three_unpaid_orders_at_most(anon_client, rack):
    period, spots = rack

    def ask(spot, phone):
        return anon_client.post(ORDERS, json={"period_id": period, "spot_ids": [spot], "name": "Pat", "phone": phone})

    for n, phone in enumerate(("651-555-0100", "(651) 555-0100", "6515550100")):
        ok(ask(spots[n], phone), 201)
    assert ask(spots[3], "651 555 0100").status_code == 429
    ok(ask(spots[3], "651-555-0199"), 201)


def test_a_refused_answer_names_its_field(admin_client, anon_client, rack):
    period, spots = rack
    sql("UPDATE spot_periods SET fields = %s::jsonb WHERE id = %s", json.dumps(
        [{"key": "color", "label": "Color", "type": "select", "options": ["Red"], "required": True}]), period)
    order = ok(hold(anon_client, period, spots[:2]), 201)
    first, second = (b["id"] for b in order["bookings"])

    def send(answers):
        return anon_client.post(f"{ORDERS}/{order['order_number']}/details", data={"payload": json.dumps({"answers": answers})})

    blank = send({first: {"color": "Red"}}).json()["detail"][0]
    assert (blank["loc"][-1], blank["msg"]) == (f"answers.{second}.color", "Color is required for spot 2")
    assert send({first: {"color": "Pink"}}).json()["detail"][0]["loc"][-1] == f"answers.{first}.color"
    sale = admin_client.post(f"{SPOTS}/orders", json={
        "period_id": period, "spot_ids": [spots[5]], "name": "Pat", "payment_method": "cash", "application_received": True})
    assert (sale.status_code, sale.json()["detail"][0]["loc"][-1]) == (400, f"answers.{spots[5]}.color")


# ------------------------------------------------------------------ keeping spots to pay later


def test_a_buyer_opens_the_emailed_link_before_spots_are_kept_for_days(anon_client, rack, mail):
    period, spots = rack
    order = ready(anon_client, period, [spots[0]], "pat@example.com")
    asked = ok(pay_later(anon_client, order))
    assert (asked["status"], asked["needs_email_confirmation"], asked["pay_by"]) == ("held", True, "")
    minutes = sql("SELECT extract(epoch FROM hold_expires_at - now()) / 60 FROM spot_orders WHERE id = %s", order["id"])[0]
    assert 25 < minutes <= 30
    (message,) = mail()
    assert message[0] == "pat@example.com"

    page = anon_client.get(link_in(message))
    assert "Keep My Spots" in page.text
    assert order_row(order)[0] == "held", "a mail scanner that opens the link must not confirm it"
    done = anon_client.post(link_in(message))
    assert done.status_code == 200 and order["order_number"] in done.text
    kept = ok(anon_client.get(f"{ORDERS}/{order['order_number']}"))
    assert (kept["status"], kept["needs_email_confirmation"], bool(kept["pay_by"])) == ("awaiting_payment", False, True)
    _, subject, body = mail()[-1]
    assert body.count(kept["other_ways_to_pay"]) == 1, "the sale has no instructions of its own"
    assert kept["other_ways_to_pay"] == f"In person or by mail: contact City Hall and give reference number {order['order_number']}."
    assert subject.startswith("[DocketHall] Pay by ")
    pay_by = subject.removeprefix("[DocketHall] Pay by ").split(" to keep")[0]
    assert f"by {pay_by}, or the spots" in done.text, "the page and the email give the date in the same words"
    assert anon_client.post(link_in(message)).status_code == 404


def test_the_link_still_keeps_the_spots_after_sales_close(anon_client, rack, mail):
    period, spots = rack
    order = ready(anon_client, period, [spots[0]])
    sql("UPDATE spot_periods SET sales_close_at = now() - interval '1 minute' WHERE id = %s", period)
    assert hold(anon_client, period, [spots[1]]).status_code == 409
    ok(pay_later(anon_client, order))
    assert anon_client.post(link_in(mail()[-1])).status_code == 200
    assert order_row(order)[0] == "awaiting_payment"


def test_only_the_latest_link_works_and_not_after_the_hold(anon_client, rack, mail):
    period, spots = rack
    order = ready(anon_client, period, [spots[0]])
    ok(pay_later(anon_client, order))
    ok(pay_later(anon_client, order))
    first, second = map(link_in, mail())
    assert anon_client.post(first).status_code == 404
    run_out(order, "1 minute")
    assert anon_client.get(second).status_code == anon_client.post(second).status_code == 404
    ok(hold(anon_client, period, [spots[0]]), 201)


def test_asking_again_does_not_hold_spots_past_two_hours(anon_client, rack, mail):
    period, spots = rack
    order = ready(anon_client, period, [spots[0]])
    sql("UPDATE spot_orders SET created_at = now() - interval '115 minutes' WHERE id = %s", order["id"])
    sql("UPDATE spot_orders SET hold_expires_at = now() + interval '1 minute' WHERE id = %s", order["id"])
    ok(pay_later(anon_client, order))
    assert sql("SELECT hold_expires_at = created_at + interval '2 hours' FROM spot_orders WHERE id = %s", order["id"]) == (True,)


def test_a_signed_in_buyer_with_a_confirmed_address_needs_no_link(api_app, rack, mail):
    period, spots = rack
    buyer = sign_up(api_app)
    own = ready(buyer, period, [spots[0]], buyer.user["email"])
    assert ok(pay_later(buyer, own))["status"] == "awaiting_payment"
    other = ready(buyer, period, [spots[1]], "someone-else@example.com")
    assert ok(pay_later(buyer, other))["needs_email_confirmation"] is True
    sql("UPDATE users SET email_verified = FALSE WHERE id = %s", buyer.user["id"])
    unproven = ready(buyer, period, [spots[2]], buyer.user["email"])
    assert ok(pay_later(buyer, unproven))["needs_email_confirmation"] is True


def test_a_token_does_not_confirm_its_owners_address(api_app, rack, mail, monkeypatch):
    period, spots = rack
    buyer = sign_up(api_app)
    order = ready(buyer, period, [spots[0]], buyer.user["email"])
    monkeypatch.setenv("ENABLE_EXPERIMENTAL_FEATURES", "true")
    assert ok(pay_later(token_browser(buyer.user, "agendas.view"), order))["needs_email_confirmation"] is True


def test_without_a_mail_server_one_address_keeps_only_a_few(anon_client, rack, limited):
    period, spots = rack
    for n in (0, 10):
        assert ok(pay_later(anon_client, ready(anon_client, period, spots[n:n + 10])))["status"] == "awaiting_payment"
    last = ready(anon_client, period, [spots[20]])
    refused = pay_later(anon_client, last)
    assert (refused.status_code, "contact city hall" in refused.json()["detail"]) == (429, True)
    assert order_row(last)[0] == "held"


def test_confirmed_buyers_do_not_use_up_the_limit_of_their_neighbours(anon_client, rack, mail, limited):
    period, spots = rack
    for n in range(0, 40, 10):
        ok(pay_later(anon_client, ready(anon_client, period, spots[n:n + 10])))
        ok_page = anon_client.post(link_in(next(m for m in reversed(mail()) if "Confirm your reservation" in m[1])))
        assert ok_page.status_code == 200
    for n in range(40, 80, 10):
        ok(hold(anon_client, period, spots[n:n + 10]), 201)


# ------------------------------------------------------------------ taking unpaid spots back


def test_staff_release_everyone_who_has_not_paid(admin_client, anon_client, rack, mail):
    period, spots = rack
    waiting = [ready(anon_client, period, [spots[n]], file=True) for n in range(3)]
    sql("UPDATE spot_orders SET status = 'awaiting_payment', hold_expires_at = now() + interval '7 days'")
    paid = waiting.pop()
    ok(admin_client.post(f"{SPOTS}/orders/{paid['id']}/payment", json={"payment_ref": "9"}))
    checking_out = ok(hold(anon_client, period, [spots[5]]), 201)
    elsewhere = staff("permits.manage")
    sent = len(mail())
    # An order for another season is not touched.
    later = sql("INSERT INTO spot_periods (name, sales_open_at, starts_at, ends_at) VALUES ('Next', now(), now(), now() + interval '1 year') RETURNING id")[0]
    sql("INSERT INTO spot_orders (order_number, period_id, buyer_name, status) VALUES ('SPT-NEXT', %s, 'Pat', 'awaiting_payment')", later)

    url = f"{SPOTS}/periods/{period}/release-unpaid"
    assert agree(anon_client, "POST", url).status_code == 401
    assert agree(elsewhere, "POST", url).status_code == 403
    assert ok(agree(admin_client, "POST", url)) == {"released": 2}
    assert [order_row(o)[0] for o in (*waiting, paid, checking_out)] == ["cancelled", "cancelled", "confirmed", "held"]
    assert sql("SELECT status FROM spot_orders WHERE order_number = 'SPT-NEXT'") == ("awaiting_payment",)
    assert [entry[3] for entry in audits("spot_order.released")] == [str(o["id"]) for o in waiting]
    assert [subject for _, subject, _ in mail()[sent:]] == [f"[DocketHall] Reservation cancelled: {o['order_number']}" for o in waiting]
    assert stored() == {order_row(paid)[2]}
    ok(hold(anon_client, period, [spots[0], spots[1]]), 201)
    assert ok(agree(admin_client, "POST", url)) == {"released": 0}
    assert agree(admin_client, "POST", f"{SPOTS}/periods/999999/release-unpaid").status_code == 404


# ------------------------------------------------------------------ the files of orders that were never paid


@pytest.mark.parametrize("who", ["buyer", "staff"])
def test_releasing_an_order_deletes_its_file(admin_client, anon_client, rack, who):
    period, spots = rack
    order = ready(anon_client, period, [spots[0]], file=True)
    other = ready(anon_client, period, [spots[1]], file=True)
    if who == "buyer":
        ok(anon_client.delete(f"{ORDERS}/{order['order_number']}"))
    else:
        ok(pay_later(anon_client, order))
        ok(agree(admin_client, "POST", f"{SPOTS}/orders/{order['id']}/release"))
    assert order_row(order)[2] == ""
    assert stored() == {order_row(other)[2]}


def test_the_file_of_an_expired_order_goes_once_no_payment_can_arrive(admin_client, anon_client, rack):
    from app.modules.spots.orders import delete_abandoned_attachments

    period, spots = rack
    old, recent, paid, held = (ready(anon_client, period, [spots[n]], file=True) for n in range(4))
    ok(pay_later(anon_client, paid))
    ok(admin_client.post(f"{SPOTS}/orders/{paid['id']}/payment", json={"payment_ref": "9"}))
    run_out(old, "4 days")
    run_out(recent, "1 day")
    ok(admin_client.get(f"{SPOTS}/orders?period_id={period}"))
    delete_abandoned_attachments()
    assert order_row(old)[2] == ""
    assert stored() == {order_row(o)[2] for o in (recent, paid, held)}
    # A late payment for the recent one still finds its file.
    ok(admin_client.post(f"{SPOTS}/orders/{recent['id']}/payment", json={"payment_ref": "10"}))
    assert admin_client.get(f"{SPOTS}/orders/{recent['id']}/attachment").content == small_pdf("proof")


def test_deleting_a_period_deletes_the_files_of_abandoned_orders(admin_client, anon_client, rack):
    period, spots = rack
    run_out(ready(anon_client, period, [spots[0]], file=True), "1 minute")
    ok(agree(admin_client, "DELETE", f"{SPOTS}/periods/{period}"))
    assert stored() == set()


def test_an_order_is_released_even_when_storage_does_not_answer(anon_client, rack, monkeypatch):
    from app import storage

    seen = []

    def broken():
        seen.append(sql("SELECT status FROM spot_orders FOR UPDATE NOWAIT"))
        raise OSError("storage is down")

    period, spots = rack
    order = ready(anon_client, period, [spots[0]], file=True)
    monkeypatch.setattr(storage.TenantStorage, "remove_object", lambda *_: broken())
    ok(anon_client.delete(f"{ORDERS}/{order['order_number']}"))
    assert seen == [("cancelled",)], "saved and unlocked before storage is asked"


# ------------------------------------------------------------------ on the buyer's My Account page


def test_my_account_says_what_each_unpaid_reservation_waits_for(api_app, anon_client, rack, mail):
    period, spots = rack
    buyer = sign_up(api_app)

    def listed():
        return ok(buyer.get("/api/my-account/summary"))["spot_orders"]

    order = ready(anon_client, period, [spots[0]], buyer.user["email"])
    assert listed() == [], "a checkout in progress is not a reservation yet"
    ok(pay_later(anon_client, order))
    [item] = listed()
    assert item["status"] == "held" and "open the link we emailed you by" in item["detail"]
    assert anon_client.post(link_in(mail()[-1])).status_code == 200
    [item] = listed()
    assert item["status"] == "awaiting_payment" and "Pay $40.00 by " in item["detail"]
    assert item["href"].startswith("/reserve/")
    sql("UPDATE spot_periods SET is_active = FALSE WHERE id = %s", period)
    assert [i["href"] for i in listed()] == [""], "the page is gone, so nothing links to it"
    run_out(order, "1 minute")
    assert listed() == []


def test_a_buyer_is_given_the_payment_page_filled_in_on_screen_and_by_email(anon_client, rack, mail, monkeypatch):
    monkeypatch.setattr(stripe_api, "get_external_payment_url", lambda conn: "https://secure.cpteller.com/terminal/portal/?op=abc")
    period, spots = rack
    email = f"{uid().lower()}@example.com"
    order = ready(anon_client, period, spots[:1], email)
    ok(pay_later(anon_client, order))
    token = link_in(mail()[-1]).split("token=")[1]

    page = anon_client.get(f"{SPOTS}/public/confirm", params={"token": token})
    assert "online, by check or in person" in page.text
    kept = anon_client.post(f"{SPOTS}/public/confirm", params={"token": token})
    assert "Pay $40.00 Online" in kept.text

    listed = ok(anon_client.get(f"{ORDERS}/{order['order_number']}"))
    url = listed["payment_url"]
    query = parse_qs(urlsplit(url).query)
    number = order["order_number"]
    assert [query[k] for k in ("op", "Amount", "Comments")] == [["abc"], ["40.00"], [number]]
    assert set(query) == {"op", "Amount", "Comments", "Account", "FirstName"}  # anyone with the number sees it
    assert listed["emails_payment_link"] is True
    (body,) = [body for to, _, body in mail() if to == email and url in body]
    # The link carries no name or address, so nobody is told that they are filled in.
    assert "filled in" not in body
    assert f"the amount is $40.00 and the reference number is {number}, then enter your own name and address" in body


# ------------------------------------------------------------------ email limits


def use_up(email, *purposes):
    for purpose in purposes:
        for _ in range(3):
            rate_limit.check_public_confirm_email_rate_limit(email, purpose)


def test_reports_sent_in_earlier_do_not_stop_paying_later(anon_client, rack, mail, limited):
    period, spots = rack
    order = ready(anon_client, period, [spots[0]], "pat@example.com")
    use_up("pat@example.com", "complaint", "service_request", "reservation", "form")
    ok(pay_later(anon_client, order))
    assert [to for to, _, _ in mail()] == ["pat@example.com"]


def test_only_so_many_links_are_sent_to_keep_spots(anon_client, rack, mail, limited):
    period, spots = rack
    order = ready(anon_client, period, [spots[0]], "pat@example.com")
    use_up("pat@example.com", "spot")
    refused = pay_later(anon_client, order)
    assert (refused.status_code, "several emails" in refused.json()["detail"], mail()) == (429, True, [])


@pytest.mark.parametrize("used_up", [False, True])
def test_the_date_to_pay_by_is_emailed_within_the_limit(anon_client, rack, limited, monkeypatch, used_up):
    from app.modules.spots import buying

    sent = []
    monkeypatch.setenv("APP_BASE_URL", "https://city.example")
    monkeypatch.setattr(buying, "send_direct_email", lambda to, *_, **__: sent.extend(to))
    period, spots = rack
    order = ready(anon_client, period, [spots[0]], "pat@example.com")
    if used_up:
        use_up("pat@example.com", "spot")
    ok(pay_later(anon_client, order))  # the city sends no mail, so nobody is asked to confirm
    assert sent == ([] if used_up else ["pat@example.com"])


def test_a_buyer_whose_unpaid_spots_are_released_is_told(admin_client, anon_client, rack, mail):
    period, spots = rack
    orders = [ready(anon_client, period, [spot], email) for spot, email in zip(spots, ("one@example.com", "two@example.com", "three@example.com"), strict=False)]
    sql("UPDATE spot_orders SET status = 'awaiting_payment' WHERE id = ANY(%s)", [o["id"] for o in orders[:2]])
    before = len(mail())
    ok(agree(admin_client, "POST", f"{SPOTS}/orders/{orders[0]['id']}/release"))
    ok(agree(admin_client, "POST", f"{SPOTS}/periods/{period}/release-unpaid"))
    assert [(to, subject) for to, subject, _ in mail()[before:]] == [
        (f"{who}@example.com", f"[DocketHall] Reservation cancelled: {order['order_number']}") for who, order in zip(("one", "two"), orders, strict=False)]


def test_a_buyer_who_paid_at_city_hall_gets_the_proof(admin_client, rack, mail):
    period, spots = rack
    paper = {"period_id": period, "name": "Pat", "payment_method": "cash", "application_received": True}
    made = ok(admin_client.post(f"{SPOTS}/orders", json={**paper, "spot_ids": spots[:1], "email": "pat@example.com"}), 201)
    ok(admin_client.post(f"{SPOTS}/orders", json={**paper, "spot_ids": spots[1:2]}), 201)
    [(to, subject, body)] = mail()
    assert (to, subject) == ("pat@example.com", f"[DocketHall] Payment received: {made['order_number']}")
    assert "Amount paid: $40.00" in body


def test_an_unpaid_reservation_opens_from_the_account_and_the_email(api_app, anon_client, rack, mail):
    period, spots = rack
    buyer = sign_up(api_app)
    sql("UPDATE users SET email = 'buyer@example.com', email_verified = TRUE WHERE id = %s", buyer.user["id"])
    order = ready(buyer, period, spots[:1], "buyer@example.com")
    ok(pay_later(buyer, order))
    link = f"?order={order['order_number']}"
    items = ok(buyer.get("/api/my-account/summary"))["spot_orders"]
    assert [i["href"].endswith(link) for i in items] == [True]
    assert any(link in body for to, _, body in mail() if to == "buyer@example.com")


def test_an_unverified_account_does_not_see_phone_only_reservations(api_app, admin_client, rack):
    period, spots = rack
    ok(admin_client.post(f"{SPOTS}/orders", json={
        "period_id": period, "spot_ids": [spots[0]], "name": "Phone Buyer", "phone": "651-555-0100",
        "payment_method": "cash", "application_received": True}), 201)
    buyer = sign_up(api_app)
    sql("UPDATE users SET email = 'unverified@example.com', email_verified = FALSE WHERE id = %s", buyer.user["id"])
    assert ok(buyer.get("/api/my-account/summary"))["spot_orders"] == []


def test_staff_see_that_a_season_without_a_shown_map_is_hidden(admin_client, rack):
    period, _ = rack
    shown = lambda: next(p for p in ok(admin_client.get(f"{SPOTS}/periods")) if p["id"] == period)["has_shown_map"]  # noqa: E731
    assert shown() is True
    sql("UPDATE spot_maps SET is_active = FALSE")
    other = ok(admin_client.post(f"{SPOTS}/maps", json={"name": f"Marina {uid()}"}), 201)["id"]
    ok(admin_client.post(f"{SPOTS}/periods", json={
        "name": "Next season", "sales_open_at": "2020-03-01T08:00", "starts_at": "2031-04-01T00:00", "ends_at": "2031-10-31T23:59",
        "price_cents": 4000, "map_ids": [other]}), 201)
    assert shown() is False  # the map of another season does not count


def pays_online(order):
    from app.db import pool
    from app.modules.spots.online_payments import _spot_order_charge

    with pool.connection() as conn:
        return _spot_order_charge(conn, order["id"], order["order_number"], None, "https://city.example")


def test_starting_to_pay_keeps_only_that_order_longer(anon_client, rack):
    period, spots = rack
    mine, other = ready(anon_client, period, spots[:1]), ready(anon_client, period, spots[1:2])
    sql("UPDATE spot_orders SET hold_expires_at = now() + interval '5 minutes'")
    assert pays_online(mine).cents == 4000
    assert minutes_held(mine) > 30 and minutes_held(other) <= 5


def test_an_order_that_ran_out_cannot_be_paid_online(anon_client, rack):
    from fastapi import HTTPException

    period, spots = rack
    order = ready(anon_client, period, spots[:1])
    sql("UPDATE spot_orders SET hold_expires_at = now() - interval '1 minute'")
    with pytest.raises(HTTPException) as refused:
        pays_online(order)
    assert (refused.value.status_code, "hold has ended" in refused.value.detail) == (404, True)


def test_each_buyer_is_told_of_their_own_order(anon_client, rack):
    from app.db import pool
    from app.modules.spots.online_payments import _describe_spot_order
    from app.modules.spots.orders import order_email

    period, spots = rack
    orders = [ready(anon_client, period, [spot], f"buyer{n}@example.com") for n, spot in enumerate(spots[:2])]
    sql("UPDATE spot_orders SET status = 'cancelled' WHERE id = %s", orders[1]["id"])
    with pool.connection() as conn:
        assert [order_email(conn, o["id"])[:2] for o in orders] == [(f"buyer{n}@example.com", o["order_number"]) for n, o in enumerate(orders)]
        assert [_describe_spot_order(conn, o["id"]).status for o in orders] == ["unpaid", "cancelled"]


def test_a_paper_order_needs_the_signed_application(admin_client, rack):
    period, spots = rack
    order = {"period_id": period, "spot_ids": spots[:1], "name": "Pat", "phone": "651-555-0142", "payment_method": "cash"}
    refused = admin_client.post(f"{SPOTS}/orders", json={**order, "application_received": False})
    assert refused.status_code == 400 and refused.json()["detail"][0]["loc"] == ["body", "application_received"]
    assert sql("SELECT count(*) FROM spot_orders")[0] == 0


def test_an_application_must_have_the_address_a_season_asks_for(admin_client, anon_client, rack):
    period, spots = rack
    order = ok(hold(anon_client, period, spots[:1]), 201)
    sql("UPDATE spot_periods SET address_required = TRUE")
    url = f"{ORDERS}/{order['order_number']}/details"
    refused = anon_client.post(url, data={"payload": "{}"})
    assert refused.status_code == 400 and refused.json()["detail"][0]["loc"] == ["body", "address"]
    ok(anon_client.post(url, data={"payload": '{"address": "1 Main St"}'}))
