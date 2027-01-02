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

"""Registering for a program: who is refused, who gets a place, who waits, what is held, and what mail is sent."""

import json
import re
from datetime import datetime, timedelta, UTC

import pytest

from app.values.field_errors import CONTACT_NEEDED
from app.values.civic_time import city_today
from tests.support.complaints import audits, during
from tests.support.integrations import staff
from tests.support.outbox import mail_settings
from tests.support.payments import ok, sql
from tests.support.permits import sign_up
from tests.support.questions import agree, question
from tests.support.website import from_address, limit_visitors

URL = "/api/calendar/programs"


def rows(query, *params):
    from app.db import pool

    with pool.connection() as conn:
        return conn.execute(query, params).fetchall()


def program(admin, **over) -> int:
    body = {"title": "Swim", "start_date": "2099-06-01", "capacity": 1, "fee_amount": "$25.00", "schedule_summary": "Mondays"}
    return ok(admin.post(URL, json={**body, **over}), 201)["id"]


def join(client, number, name="Sam", email="", phone="555-0100", **over):
    return client.post(f"{URL}/{number}/register", json={
        "participant_name": name, "contact_email": email, "contact_phone": phone, **over})


def refused(res, status, detail):
    assert (res.status_code, res.json()["detail"]) == (status, detail)


def enroll(number, count, status="confirmed", phone="555-0199"):
    """Add registrations straight to the database, oldest first."""
    sql("INSERT INTO program_registrations (program_id, registration_number, participant_name, contact_phone, status) "
        "SELECT %s, %s || '-' || %s || '-' || n, 'Child ' || n, %s, %s FROM generate_series(1, %s) n",
        number, number, status, phone, status, count)


def expire(registration):
    sql("UPDATE program_registrations SET hold_expires_at = now() - interval '1 minute' WHERE id = %s", registration["id"])


def link_unopened(registration):
    """The day to open the emailed link has passed."""
    sql("UPDATE program_registrations SET confirm_expires_at = now() - interval '1 minute' WHERE id = %s", registration["id"])


def open_link(client, number, message):
    return client.post(f"{URL}/{number}/register", json={"confirm_token": message[2].split("&confirm_registration=")[1]})


def status(registration):
    return sql("SELECT status FROM program_registrations WHERE id = %s", registration["id"])[0]


def hold_days(registration) -> float:
    left = datetime.fromisoformat(registration["hold_expires_at"]) - datetime.now(UTC)
    return round(left / timedelta(days=1), 2)


@pytest.fixture()
def mail(monkeypatch):
    """Working mail that also tells the recreation office. Returns a reader of what is waiting to be sent, oldest first."""
    from app.credentials.crypto import decrypt_secret

    monkeypatch.setenv("APP_BASE_URL", "https://city.example")
    mail_settings()
    sql("INSERT INTO core_integrations (provider, enabled, config) VALUES ('email_routing', TRUE, %s::jsonb)",
        json.dumps({"calendar_program_registration": {"extra_emails": "office@example.com"}}))
    return lambda: [(m["to"][0], m["subject"], m["body"]) for m in (
        json.loads(decrypt_secret(r["payload"])) for r in rows("SELECT payload FROM core_outbox WHERE kind = 'email' ORDER BY id"))]


# ------------------------------------------------------------------ refusals


def test_a_name_and_a_way_to_reach_the_family_are_required(admin_client, anon_client):
    pid = program(admin_client)
    unnamed = join(anon_client, pid, "  ", phone="")
    assert unnamed.status_code == 400
    assert [(d["loc"][-1], d["msg"]) for d in unnamed.json()["detail"]] == [("participant_name", "Field required")]
    unreachable = join(anon_client, pid, phone=" ")
    assert unreachable.status_code == 400
    assert [(d["loc"][-1], d["msg"]) for d in unreachable.json()["detail"]] == [
        ("contact_email", CONTACT_NEEDED), ("contact_phone", "")]


def test_the_request_is_checked_before_the_program(anon_client):
    assert join(anon_client, 999999, "").status_code == 400
    refused(join(anon_client, 999999), 404, "Program not found")


def test_a_program_that_is_not_public_cannot_be_found(admin_client, anon_client):
    refused(join(anon_client, program(admin_client, is_public=False, status="closed")), 404, "Program not found")


@pytest.mark.parametrize("state", ["closed", "cancelled"])
def test_a_program_that_is_not_open_takes_nobody(admin_client, anon_client, state):
    pid = program(admin_client, status=state, registration_deadline="2020-01-01")
    refused(join(anon_client, pid), 400, f"Registration is currently {state} for this program")


def test_nobody_can_register_after_the_deadline(admin_client, anon_client):
    refused(join(anon_client, program(admin_client, registration_deadline="2020-01-01")), 400, "Registration deadline has passed")


def test_staff_are_told_when_a_name_and_contact_register_again(admin_client, anon_client, mail):
    pid = program(admin_client, capacity=9)

    def looks_repeated(*args, **contact) -> bool:
        ok(join(anon_client, pid, *args, **contact), 201)
        return "Possible duplicate" in [body for to, _, body in mail() if to == "office@example.com"][-1]

    assert not looks_repeated("Sam", "kim@example.com")
    assert looks_repeated(" sam ", "KIM@example.com")
    assert not looks_repeated("Sam", "lee@example.com")
    assert not looks_repeated("Sam", phone="555-0101")
    assert looks_repeated("SAM", phone=" 555-0101 ")


def test_a_cancelled_registration_can_be_made_again(admin_client, api_app):
    pid, parent = program(admin_client, capacity=9), sign_up(api_app)
    first = ok(join(parent, pid, "Sam", parent.user["email"]), 201)
    refused(join(parent, pid, " sam ", parent.user["email"]), 409, "This participant is already registered for this program")
    ok(agree(admin_client, "PATCH", f"{URL}/registrations/{first['id']}", json={"status": "cancelled"}))
    ok(join(parent, pid, "Sam", parent.user["email"]), 201)


def test_someone_on_the_waitlist_cannot_join_it_again(admin_client, api_app):
    pid, parent = program(admin_client), sign_up(api_app)
    enroll(pid, 1)
    assert ok(join(parent, pid, "Sam", parent.user["email"]), 201)["status"] == "waitlisted"
    assert join(parent, pid, "Sam", parent.user["email"]).status_code == 409


@pytest.mark.parametrize("contact", [{"email": "Kim@example.com"}, {"phone": "555-0123"}])
def test_one_contact_registers_ten_participants(admin_client, anon_client, contact):
    pid = program(admin_client, capacity=0)
    for n in range(10):
        ok(join(anon_client, pid, f"Child {n}", **contact), 201)
    refused(join(anon_client, pid, "One more", **contact), 429, "Maximum registrations reached for this contact on this program")
    ok(join(anon_client, pid, "One more", "someone-else@example.com"), 201)
    ok(join(anon_client, program(admin_client), "One more", **contact), 201)


def test_a_program_without_a_limit_still_stops_at_five_thousand(admin_client, anon_client):
    pid = program(admin_client, capacity=0)
    enroll(pid, 4999)
    assert ok(join(anon_client, pid), 201)["status"] == "confirmed"
    refused(join(anon_client, pid, "Lee"), 409, "Program registration cap reached")


def test_a_refused_registration_changes_nothing(admin_client, anon_client, api_app, mail):
    pid, parent = program(admin_client, capacity=2), sign_up(api_app)
    held = ok(join(anon_client, pid, "Ann", "kim@example.com"), 201)
    ok(join(parent, pid, "Bo", parent.user["email"]), 201)
    waiting = ok(join(anon_client, pid, "Cy", "kim@example.com"), 201)
    expire(held)
    before = len(mail())
    assert join(parent, pid, "Bo", parent.user["email"]).status_code == 409
    assert (status(held), status(waiting), len(mail())) == ("confirmed", "waitlisted", before)
    assert audits("calendar.registration") == []


# ------------------------------------------------------------------ places and the waitlist


def test_the_last_place_then_the_waitlist(admin_client, anon_client):
    pid = program(admin_client, capacity=2)
    enroll(pid, 1)
    last, next_one = ok(join(anon_client, pid, "Ann"), 201), ok(join(anon_client, pid, "Bo"), 201)
    assert (last["status"], hold_days(last)) == ("confirmed", 7)
    assert (next_one["status"], next_one["hold_expires_at"]) == ("waitlisted", None)


def test_two_people_cannot_both_get_the_last_place(admin_client, anon_client):
    pid = program(admin_client)
    (first, second) = during("SELECT 1 FROM recreation_programs WHERE id = %s FOR UPDATE", (pid,),
                             lambda: join(anon_client, pid, "Ann"), lambda: join(anon_client, pid, "Bo"))
    assert sorted([ok(first, 201)["status"], ok(second, 201)["status"]]) == ["confirmed", "waitlisted"]


def test_an_expired_hold_goes_to_the_waitlist_before_a_newcomer(admin_client, anon_client, mail):
    pid = program(admin_client)
    held = ok(join(anon_client, pid, "Ann", "ann@example.com"), 201)
    waiting = ok(join(anon_client, pid, "Bo", "bo@example.com"), 201)
    expire(held)
    newcomer = ok(join(anon_client, pid, "Cy", "cy@example.com"), 201)
    assert (status(held), status(waiting), newcomer["status"]) == ("cancelled", "confirmed", "waitlisted")
    assert audits("calendar.registration") == [
        ("system", "calendar.registration_expire", "program_registrations", str(held["id"]))]
    assert [(to, subject.split(":")[0]) for to, subject, _ in mail()[-3:]] == [
        ("bo@example.com", "[DocketHall] Waitlist Spot Open"),
        ("cy@example.com", f"[DocketHall] Program Registration {newcomer['registration_number']} — Swim"),
        ("office@example.com", "[DocketHall] New Program Registration")]


def test_a_newcomer_takes_an_expired_hold_when_nobody_waits(admin_client, anon_client):
    pid = program(admin_client)
    held = ok(join(anon_client, pid, "Ann"), 201)
    expire(held)
    assert ok(join(anon_client, pid, "Bo"), 201)["status"] == "confirmed"
    assert status(held) == "cancelled"


def test_a_cancelled_place_goes_to_the_one_who_waited_longest(admin_client, anon_client, mail):
    pid = program(admin_client)
    first, second, third = (ok(join(anon_client, pid, n, f"{n}@example.com".lower()), 201) for n in ("Ann", "Bo", "Cy"))
    ok(open_link(anon_client, pid, next(m for m in mail() if m[0] == "bo@example.com")), 201)
    changed = ok(agree(admin_client, "PATCH", f"{URL}/registrations/{first['id']}", json={"status": "cancelled"}))
    assert changed["promoted_registration_number"] == second["registration_number"]
    assert (status(second), status(third)) == ("confirmed", "waitlisted")
    (to, subject, body), lost = mail()[-2:]
    assert (to, subject) == ("bo@example.com", f"[DocketHall] Waitlist Spot Open: {second['registration_number']} — Swim")
    assert lost[:2] == ("ann@example.com", f"[DocketHall] Program Registration {first['registration_number']} Cancelled — Swim")
    assert "Participant: Bo\n" in body
    assert "\nFee: $" in body and "(unpaid)" in body.lower()
    assert "Your spot is held for 7 days. Pay the fee online or at City Hall to keep it." in body
    assert body.endswith(f"https://city.example/reserve/program-{pid}")


def test_a_place_goes_to_the_next_person_when_staff_move_someone_back_to_the_waitlist(admin_client, anon_client, mail):
    pid = program(admin_client)
    first, second, third = (ok(join(anon_client, pid, n, f"{n}@example.com".lower()), 201) for n in ("Ann", "Bo", "Cy"))
    changed = ok(agree(admin_client, "PATCH", f"{URL}/registrations/{first['id']}", json={"status": "waitlisted"}))
    assert (changed["status"], changed["promoted_registration_number"]) == ("waitlisted", second["registration_number"])
    assert [status(r) for r in (first, second, third)] == ["waitlisted", "confirmed", "waitlisted"]
    assert [m[:2] for m in mail()[-2:]] == [
        ("bo@example.com", f"[DocketHall] Waitlist Spot Open: {second['registration_number']} — Swim"),
        ("ann@example.com", f"[DocketHall] Program Registration {first['registration_number']} Waitlisted — Swim"),
    ]


def test_someone_moved_back_to_an_empty_waitlist_does_not_get_the_place_again(admin_client, anon_client):
    pid = program(admin_client)
    only = ok(join(anon_client, pid, "Ann"), 201)
    changed = ok(agree(admin_client, "PATCH", f"{URL}/registrations/{only['id']}", json={"status": "waitlisted"}))
    assert "promoted_registration_number" not in changed
    assert status(only) == "waitlisted"


def test_someone_leaving_the_waitlist_moves_nobody_up(admin_client, anon_client):
    pid = program(admin_client)
    _, second, third = (ok(join(anon_client, pid, name), 201) for name in ("Ann", "Bo", "Cy"))
    changed = ok(agree(admin_client, "PATCH", f"{URL}/registrations/{second['id']}", json={"status": "cancelled"}))
    assert "promoted_registration_number" not in changed
    assert status(third) == "waitlisted"


def test_nobody_moves_up_in_a_cancelled_program(admin_client, anon_client, mail):
    pid = program(admin_client)
    first, second = (ok(join(anon_client, pid, name, f"{name}@example.com".lower()), 201) for name in ("Ann", "Bo"))
    ok(agree(admin_client, "PATCH", f"{URL}/{pid}", json={"status": "cancelled"}))
    before = len(mail())
    changed = ok(agree(admin_client, "PATCH", f"{URL}/registrations/{first['id']}", json={"status": "cancelled"}))
    assert "promoted_registration_number" not in changed
    ok(admin_client.patch(f"{URL}/{pid}", json={"capacity": 5}))
    assert (status(first), status(second), len(mail())) == ("cancelled", "waitlisted", before)


def test_staff_cannot_confirm_more_than_there_are_places(admin_client, anon_client):
    pid = program(admin_client)
    first, second = (ok(join(anon_client, pid, name), 201) for name in ("Ann", "Bo"))
    url = f"{URL}/registrations/{second['id']}"
    refused(admin_client.patch(url, json={"status": "confirmed"}), 409, "Program is already at capacity")
    ok(admin_client.patch(f"{URL}/registrations/{first['id']}", json={"status": "confirmed"}))
    ok(admin_client.patch(f"{URL}/{pid}", json={"capacity": 0}))
    ok(agree(admin_client, "PATCH", url, json={"status": "waitlisted"}))
    confirmed = ok(admin_client.patch(url, json={"status": "confirmed", "staff_notes": " Called "}))
    assert (confirmed["status"], confirmed["staff_notes"], confirmed["hold_expires_at"]) == ("confirmed", "Called", None)
    refused(admin_client.patch(f"{URL}/registrations/999999", json={"status": "confirmed"}), 404, "Registration not found")


@pytest.mark.parametrize("payment", ["paid", "waived"])
def test_settling_the_fee_keeps_the_place(admin_client, anon_client, payment):
    held = ok(join(anon_client, program(admin_client)), 201)
    url = f"{URL}/registrations/{held['id']}"
    assert ok(admin_client.patch(url, json={"staff_notes": "Called"}))["hold_expires_at"] == held["hold_expires_at"]
    assert ok(agree(admin_client, "PATCH", url, json={"payment_status": payment}))["hold_expires_at"] is None
    assert sql("SELECT confirmed_at IS NOT NULL FROM program_registrations WHERE id = %s", held["id"]) == (True,)


def test_listing_programs_does_not_wait_for_one_that_is_being_changed(admin_client, anon_client):
    pid, other = program(admin_client), program(admin_client)
    busy, free = ok(join(anon_client, pid), 201), ok(join(anon_client, other), 201)
    expire(busy)
    expire(free)
    still_running = []
    (listed,) = during("SELECT 1 FROM recreation_programs WHERE id = %s FOR UPDATE", (pid,),
                       lambda: anon_client.get(f"{URL}/public"),
                       meanwhile=lambda conn: still_running.append(status(free)))
    assert still_running == ["cancelled"]
    assert {p["id"]: p["enrolled_count"] for p in ok(listed)} == {pid: 1, other: 0}


@pytest.mark.parametrize("over", [{"status": "cancelled"}, {"start_date": "2020-01-01"}])
def test_holds_in_cancelled_and_past_programs_are_left_alone(admin_client, anon_client, over):
    pid = program(admin_client)
    held = ok(join(anon_client, pid), 201)
    expire(held)
    ok(agree(admin_client, "PATCH", f"{URL}/{pid}", json=over))
    ok(anon_client.get(f"{URL}/public"))
    assert status(held) == "confirmed"


# ------------------------------------------------------------------ free and paid places, and the mail about them


def test_a_paid_place_entered_by_staff_is_held_for_a_week(admin_client, mail):
    pid = program(admin_client)
    made = ok(join(admin_client, pid, " Sam ", " kim@example.com ", participant_age=" 9 ", guardian_name=" Kim ", notes=" Shy "), 201)
    assert re.fullmatch(rf"REG-{city_today().year}-{made['id']:04d}-[0-9A-F]{{8}}", made["registration_number"])
    shown = ("status", "payment_status", "fee_text", "participant_name", "participant_age", "guardian_name", "notes",
             "program_id", "program_title", "schedule_summary", "start_date", "confirmation_emailed")
    assert [made[key] for key in shown] == [
        "confirmed", "unpaid", "$25.00", "Sam", "9", "Kim", "Shy", pid, "Swim", "Mondays", "2099-06-01", False]
    assert hold_days(made) == 7
    (to, subject, body), office = mail()
    assert (to, subject) == ("kim@example.com", f"[DocketHall] Program Registration {made['registration_number']} — Swim")
    assert body == (
        f"Hello,\n\nRegistration Number: {made['registration_number']}\nProgram: Swim\nSchedule: Mondays\nStatus: Held\n"
        "Fee: $25.00 (unpaid)\n\nYour spot is held for 7 days. Pay the fee online or at City Hall to keep it.\n"
        f"\n\nOpen it online: https://city.example/reserve/program-{pid}")
    assert office == (
        "office@example.com", f"[DocketHall] New Program Registration: {made['registration_number']} — Swim",
        "Participant: Sam\nStatus: Confirmed\nContact: kim@example.com"
        f"\n\nOpen it online (sign-in required): https://city.example/app#calendar-manage/programs?edit=roster-{pid}")


def test_a_free_place_is_held_one_day_for_the_emailed_link(admin_client, anon_client, mail):
    pid = program(admin_client, fee_amount="Free", schedule_summary="")
    made = ok(join(anon_client, pid, email="kim@example.com"), 201)
    assert (made["payment_status"], made["confirmation_emailed"], hold_days(made)) == ("waived", True, 1)
    body = mail()[0][2]
    assert "Schedule: 1 Jun 2099\nStatus: Held\nFee: Free\n" in body
    assert "Your spot is held for 1 day. Open the link below and choose Confirm My Spot to keep it." in body
    token = body.split("&confirm_registration=")[1]
    assert f"/reserve/program-{pid}?program={pid}&" in body
    kept = ok(anon_client.post(f"{URL}/{pid}/register", json={"confirm_token": token}), 201)
    assert kept == {"id": made["id"], "registration_number": made["registration_number"], "program_id": pid,
                    "status": "confirmed", "program_title": "Swim", "hold_expires_at": None,
                    "fee_text": "Free", "total_cents": 0, "payment_status": "waived"}


def test_a_link_only_confirms_a_place_in_its_own_program_that_is_still_held(admin_client, anon_client, mail):
    pid = program(admin_client, fee_amount="Free")
    made = ok(join(anon_client, pid, email="kim@example.com"), 201)
    link = {"confirm_token": mail()[0][2].split("&confirm_registration=")[1]}
    gone = "This confirmation link has expired. Register again, or contact the city."
    refused(anon_client.post(f"{URL}/{program(admin_client)}/register", json=link), 404, gone)
    ok(agree(admin_client, "PATCH", f"{URL}/registrations/{made['id']}", json={"status": "cancelled"}))
    refused(anon_client.post(f"{URL}/{pid}/register", json=link), 404, gone)


@pytest.mark.parametrize("email", ["", "kim@example.com"])
def test_a_free_place_is_held_a_week_when_no_link_can_be_sent(admin_client, anon_client, email):
    made = ok(join(anon_client, program(admin_client, fee_amount="Free"), email=email), 201)
    assert (made["confirmation_emailed"], hold_days(made)) == (False, 7)
    stored = sql("SELECT hold_expires_at FROM program_registrations WHERE id = %s", made["id"])[0]
    assert stored == datetime.fromisoformat(made["hold_expires_at"])


def test_a_waitlisted_resident_is_told_so(admin_client, anon_client, mail):
    pid = program(admin_client, fee_amount="Free")
    enroll(pid, 1)
    made = ok(join(anon_client, pid, email="kim@example.com"), 201)
    assert (made["status"], made["confirmation_emailed"], made["hold_expires_at"]) == ("waitlisted", True, None)
    body = mail()[0][2]
    assert "Status: Waitlisted\n" in body
    assert "The program is currently at capacity, so you have been placed on the waitlist." in body
    assert "Open the link below within 1 day and choose Confirm My Spot to keep your turn." in body
    assert "confirm_registration" in body


def test_a_free_place_from_the_waitlist_is_kept_by_its_link(admin_client, anon_client, mail):
    pid = program(admin_client, fee_amount="Free")
    enroll(pid, 1)
    made = ok(join(anon_client, pid, email="kim@example.com"), 201)
    raised = ok(admin_client.patch(f"{URL}/{pid}", json={"capacity": 2}))
    assert raised["promoted_registration_numbers"] == [made["registration_number"]]
    body = mail()[-1][2]
    assert "Your spot is held for 1 day. Open the link below and choose Confirm My Spot to keep it." in body
    ok(anon_client.post(f"{URL}/{pid}/register", json={"confirm_token": body.split("&confirm_registration=")[1]}), 201)
    expire(made)
    ok(anon_client.get(f"{URL}/public"))
    assert status(made) == "confirmed"


@pytest.mark.parametrize("fee", ["Free", "$25.00"])
def test_a_verified_address_confirms_only_a_free_place(admin_client, applicant_client, mail, fee):
    me = ok(applicant_client.get("/api/me"))
    email = sql("UPDATE users SET email_verified = TRUE WHERE username = %s RETURNING email", me.get("user", me)["username"])[0]
    pid = program(admin_client, capacity=3, fee_amount=fee)
    made = ok(join(applicant_client, pid, email=email.upper()), 201)
    if fee == "Free":
        assert (made["hold_expires_at"], made["confirmation_emailed"]) == (None, False)
        assert "Status: Confirmed\n" in mail()[0][2] and "Your spot is confirmed." in mail()[0][2]
    else:
        assert hold_days(made) == 7
    assert ok(join(applicant_client, pid, "Lee", "someone-else@example.com"), 201)["hold_expires_at"]


def test_a_verified_resident_moved_up_from_the_waitlist_keeps_the_place(admin_client, applicant_client, mail):
    me = ok(applicant_client.get("/api/me"))
    email = sql("UPDATE users SET email_verified = TRUE WHERE username = %s RETURNING email", me.get("user", me)["username"])[0]
    pid = program(admin_client, fee_amount="Free")
    enroll(pid, 1)
    made = ok(join(applicant_client, pid, email=email), 201)
    ok(admin_client.patch(f"{URL}/{pid}", json={"capacity": 2}))
    assert "Your spot is confirmed." in mail()[-1][2]
    assert sql("SELECT status, hold_expires_at FROM program_registrations WHERE id = %s", made["id"]) == ("confirmed", None)


# ------------------------------------------------------------------ an address that nobody has confirmed yet


def test_a_place_whose_link_nobody_opens_goes_to_the_next_person_after_a_day(admin_client, anon_client, mail):
    pid = program(admin_client)
    first, second, third = (ok(join(anon_client, pid, n, f"{n}@example.com".lower()), 201) for n in ("Ann", "Bo", "Cy"))
    assert (hold_days(first), first["confirmation_emailed"]) == (1, True)
    assert "Your spot is held for 1 day. Open the link below and choose Confirm My Spot to get more time to pay" in mail()[0][2]
    link_unopened(first)
    link_unopened(second)
    ok(anon_client.get(f"{URL}/public"))
    assert [status(r) for r in (first, second, third)] == ["cancelled", "cancelled", "confirmed"]
    left = sql("SELECT round(extract(epoch FROM hold_expires_at - now()) / 86400) FROM program_registrations WHERE id = %s", third["id"])
    assert left == (1,), "the next one has not confirmed their address either"


def test_opening_the_link_starts_the_week_to_pay_once(admin_client, anon_client, mail):
    pid = program(admin_client)
    made = ok(join(anon_client, pid, email="kim@example.com"), 201)
    link = mail()[0]
    kept = ok(open_link(anon_client, pid, link), 201)
    assert (kept["status"], hold_days(kept)) == ("confirmed", 7)
    sql("UPDATE program_registrations SET hold_expires_at = now() + interval '2 days' WHERE id = %s", made["id"])
    assert hold_days(ok(open_link(anon_client, pid, link), 201)) == 2
    expire(made)
    ok(anon_client.get(f"{URL}/public"))
    assert status(made) == "cancelled"


@pytest.mark.parametrize("fee", ["Free", "$25.00"])
def test_a_confirmed_turn_on_the_waitlist_stays_and_gets_the_usual_place(admin_client, anon_client, mail, fee):
    pid = program(admin_client, fee_amount=fee)
    enroll(pid, 1)
    made = ok(join(anon_client, pid, email="kim@example.com"), 201)
    kept = ok(open_link(anon_client, pid, mail()[0]), 201)
    assert (kept["status"], kept["hold_expires_at"]) == ("waitlisted", None)
    ok(admin_client.patch(f"{URL}/{pid}", json={"capacity": 2}))
    expected = "Your spot is confirmed." if fee == "Free" else "Your spot is held for 7 days. Pay the fee"
    assert expected in mail()[-1][2]
    assert status(made) == "confirmed"


def test_registrations_made_without_a_link_to_open_keep_their_terms(admin_client, anon_client):
    """Those from before links were asked for look the same: nothing says when they must be confirmed."""
    pid = program(admin_client)
    held, waiting = ok(join(anon_client, pid, "Ann"), 201), ok(join(anon_client, pid, "Bo", "bo@example.com"), 201)
    expire(waiting)
    sql("UPDATE program_registrations SET created_at = now() - interval '6 days'")
    ok(anon_client.get(f"{URL}/public"))
    assert (hold_days(held), status(held), status(waiting)) == (7, "confirmed", "waitlisted")


def test_staff_and_confirmed_residents_do_not_wait_for_a_link(admin_client, api_app, mail):
    pid, parent = program(admin_client, capacity=2), sign_up(api_app)
    entered = ok(join(staff("calendar.manage"), pid, "Ann", "ann@example.com"), 201)
    own = ok(join(parent, pid, "Bo", parent.user["email"]), 201)
    waiting = ok(join(parent, pid, "Cy", parent.user["email"]), 201)
    assert (hold_days(entered), hold_days(own), waiting["status"]) == (7, 7, "waitlisted")
    assert rows("SELECT 1 FROM program_registrations WHERE confirm_expires_at IS NOT NULL") == []


def test_a_decision_by_staff_ends_the_wait_for_the_link(admin_client, anon_client, mail):
    pid = program(admin_client, capacity=2)
    kept, moved = (ok(join(anon_client, pid, n, f"{n}@example.com".lower()), 201) for n in ("Ann", "Bo"))
    ok(admin_client.patch(f"{URL}/registrations/{kept['id']}", json={"status": "confirmed"}))
    ok(agree(admin_client, "PATCH", f"{URL}/registrations/{moved['id']}", json={"status": "waitlisted"}))
    assert rows("SELECT 1 FROM program_registrations WHERE confirm_expires_at IS NOT NULL") == []


def test_mail_repeats_a_typed_name_only_to_a_confirmed_address(admin_client, anon_client, mail):
    pid = program(admin_client, fee_amount="Free")
    enroll(pid, 1)
    typed = "Visit evil.example now"
    made = ok(join(anon_client, pid, typed, "kim@example.com", guardian_name=typed, notes=typed), 201)
    ok(admin_client.patch(f"{URL}/{pid}", json={"capacity": 2}))
    to_resident = [body for to, _, body in mail() if to == "kim@example.com"]
    assert len(to_resident) == 2 and typed not in "".join(to_resident)
    assert f"Registration #: {made['registration_number']}\n" in to_resident[1]


def test_one_internet_address_has_only_so_many_unconfirmed_registrations(admin_client, anon_client, api_app, mail, monkeypatch):
    from app.limits import rate_limit

    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    rate_limit.rate_limiter.reset()
    pid, parent = program(admin_client, capacity=0), sign_up(api_app)
    for n in range(10):
        ok(join(anon_client, pid, f"Child {n}", f"child{n}@example.com"), 201)
        rate_limit.rate_limiter.reset()
    late = join(anon_client, pid, "Late", "late@example.com")
    assert (late.status_code, "your internet connection" in late.json()["detail"]) == (429, True)
    ok(join(parent, pid, "Lee", parent.user["email"]), 201)
    ok(join(admin_client, pid, "Walk-in"), 201)
    ok(open_link(anon_client, pid, next(m for m in mail() if m[0] == "child0@example.com")), 201)
    ok(join(anon_client, pid, "Late", "late@example.com"), 201)
    rate_limit.rate_limiter.reset()


def by_phone(client, number, monkeypatch, n):
    """A family with its own connection and phone, and no email address."""
    from_address(monkeypatch, f"198.51.100.{n}")
    return join(client, number, f"Child {n}", phone=f"555-01{n:02}")


@pytest.mark.parametrize("change", [
    "status = 'cancelled'", "confirmed_at = now()", "payment_status = 'paid'", "client_key = ''", "contact_email = 'kim@example.com'"])
def test_families_with_only_a_phone_number_hold_at_most_half_of_a_program(admin_client, anon_client, monkeypatch, change):
    limit_visitors(monkeypatch)
    pid, other = program(admin_client, capacity=4), program(admin_client, capacity=4)
    first = ok(by_phone(anon_client, pid, monkeypatch, 1), 201)
    ok(by_phone(anon_client, pid, monkeypatch, 2), 201)
    full = by_phone(anon_client, pid, monkeypatch, 3)
    assert (full.status_code, full.json()["detail"][0]["loc"][-1]) == (400, "contact_email")
    ok(by_phone(anon_client, other, monkeypatch, 3), 201)
    ok(join(anon_client, pid, "Ann", "ann@example.com"), 201)
    ok(join(admin_client, pid, "Walk-in", phone="555-0150"), 201)
    sql(f"UPDATE program_registrations SET {change} WHERE id = %s", first["id"])
    ok(by_phone(anon_client, pid, monkeypatch, 3), 201)


@pytest.mark.parametrize("change", ["status = 'cancelled'", "contact_verified = TRUE", "confirmed_at = now()", "payment_status = 'paid'"])
def test_a_settled_registration_makes_room_for_another_from_the_same_connection(admin_client, anon_client, monkeypatch, change):
    from app.modules.reservations import program_registration

    limit_visitors(monkeypatch)
    monkeypatch.setattr(program_registration, "MAX_UNCONFIRMED_PER_CLIENT", 2)
    from_address(monkeypatch, "198.51.100.7")
    pid = program(admin_client, capacity=100)
    first = [ok(join(anon_client, pid, name, f"{name}@example.com"), 201) for name in ("ann", "bo")][0]
    late = join(anon_client, pid, "cy", "cy@example.com")
    assert (late.status_code, "waiting to be confirmed" in late.json()["detail"]) == (429, True)
    sql(f"UPDATE program_registrations SET {change} WHERE id = %s", first["id"])
    ok(join(anon_client, pid, "cy", "cy@example.com"), 201)


def test_a_program_without_a_limit_takes_any_number_of_phone_registrations(admin_client, anon_client, monkeypatch):
    limit_visitors(monkeypatch)
    pid = program(admin_client, capacity=0)
    for n in range(3):
        ok(by_phone(anon_client, pid, monkeypatch, n), 201)


def test_one_internet_address_cannot_take_most_of_a_program_with_many_mailboxes(admin_client, anon_client, api_app, mail, monkeypatch):
    from app.modules.reservations import program_registration

    limit_visitors(monkeypatch)
    monkeypatch.setattr(program_registration, "MAX_UNCONFIRMED_PER_CLIENT", 2)
    pid, other, parent = program(admin_client, capacity=6), program(admin_client, capacity=6), sign_up(api_app)

    def confirmed(number, name):
        made = ok(join(anon_client, number, name, f"{name}@example.com"), 201)
        ok(open_link(anon_client, number, next(m for m in mail() if m[0] == f"{name}@example.com")), 201)
        return made

    from_address(monkeypatch, "198.51.100.7")
    first = [confirmed(pid, name) for name in ("ann", "bo", "cy")][0]
    late = join(anon_client, pid, "di", "di@example.com")
    assert (late.status_code, "were taken from your internet connection" in late.json()["detail"]) == (429, True)
    confirmed(other, "ed")
    ok(join(parent, pid, "Lee", parent.user["email"]), 201)
    sql("UPDATE program_registrations SET status = 'cancelled' WHERE id = %s", first["id"])
    ok(join(anon_client, pid, "di", "di@example.com"), 201)
    from_address(monkeypatch, "198.51.100.8")
    ok(join(anon_client, pid, "flo", "flo@example.com"), 201)


def test_plus_addresses_share_the_limit_of_their_mailbox(admin_client, anon_client):
    pid = program(admin_client, capacity=0)
    for n in range(10):
        ok(join(anon_client, pid, f"Child {n}", f"kim+{n}@example.com"), 201)
    assert join(anon_client, pid, "One more", "KIM@example.com").status_code == 429
    assert rows("SELECT contact_email FROM program_registrations ORDER BY id LIMIT 1")[0][0] == "kim+0@example.com"


def test_other_systems_hear_of_a_registration(admin_client, anon_client):
    from app.credentials.crypto import decrypt_secret

    sql("INSERT INTO outbound_webhooks (name, target_url, events) VALUES ('CRM', 'https://crm.example', '[\"program.registered\"]')")
    pid = program(admin_client)
    made = ok(join(anon_client, pid), 201)
    ((payload,),) = rows("SELECT payload FROM core_outbox WHERE kind = 'webhook'")
    assert json.loads(decrypt_secret(payload))["envelope"]["data"] == {
        "registration_number": made["registration_number"], "program_id": pid, "program_title": "Swim", "status": "confirmed"}


def test_cancelling_a_program_tells_everyone_with_an_email_and_takes_no_money(admin_client, anon_client, mail, monkeypatch):
    from app.payments import stripe_routes

    number = program(admin_client, capacity=2)
    paid, unpaid, waiting, gone = (
        ok(join(admin_client, number, name=name, email=f"{name}@example.com", phone=""), 201)
        for name in ("paid", "unpaid", "waiting", "gone")
    )
    ok(join(admin_client, number, name="caller"), 201)
    ok(agree(admin_client, "PATCH", f"{URL}/registrations/{paid['id']}", json={"payment_status": "paid"}))
    ok(agree(admin_client, "PATCH", f"{URL}/registrations/{gone['id']}", json={"status": "cancelled"}))
    other = program(admin_client, title="Chess")
    ok(join(admin_client, other, email="chess@example.com"), 201)
    before = len(mail())

    ok(agree(admin_client, "PATCH", f"{URL}/{number}", json={"status": "cancelled"}))

    sent = {to: body for to, subject, body in mail()[before:] if subject.startswith("[DocketHall] Program Cancelled")}
    assert set(sent) == {"paid@example.com", "unpaid@example.com", "waiting@example.com"}
    assert "Contact City Hall about a refund" in sent["paid@example.com"]
    assert "Do not pay the fee" in sent["unpaid@example.com"]
    after = len(mail())
    ok(agree(admin_client, "PATCH", f"{URL}/{number}", json={"status": "cancelled", "title": "Swim"}))
    assert len(mail()) == after

    found = ok(anon_client.get(f"{URL}/registrations/public-lookup?registration_number={unpaid['registration_number']}"))
    assert (found["status"], found["program_cancelled"], found["hold_expires_at"]) == ("cancelled", True, None)
    assert waiting["status"] == "waitlisted"

    monkeypatch.setattr("app.payments.stripe_api.get_active_stripe_secrets", lambda: ("sk_test_1", "whsec_1", "usd"))
    monkeypatch.setattr(stripe_routes, "get_app_base_url", lambda *a, **k: "https://city.example")
    res = admin_client.post("/api/payments/checkout", json={
        "item_type": "program_registration", "item_id": unpaid["id"], "reference_number": unpaid["registration_number"]})
    refused(res, 400, "This program was cancelled, so no payment is needed")

    # A checkout begun before the cancellation is kept for staff, not credited.
    outcome = stripe_routes._settle_captured_payment(
        "program_registration", unpaid["id"], "cs_test_late", 2500, "usd", "usd", source="test")
    assert outcome == "unapplied"
    assert sql("SELECT reason FROM unapplied_payments WHERE session_id = 'cs_test_late'")[0] == "the program was cancelled"
    assert sql("SELECT payment_status FROM program_registrations WHERE id = %s", unpaid["id"])[0] == "unpaid"


def test_a_cancelled_programs_emailed_link_keeps_nothing(admin_client, anon_client, mail):
    number = program(admin_client, fee_amount="$0.00")
    ok(join(anon_client, number, email="pat@example.com", phone=""), 201)
    link = next(m for m in mail() if "confirm_registration=" in m[2])
    ok(agree(admin_client, "PATCH", f"{URL}/{number}", json={"status": "cancelled"}))
    refused(open_link(anon_client, number, link), 400, "This program was cancelled")


def test_an_ended_or_past_deadline_program_shows_as_closed_and_ended_ones_last(admin_client, anon_client):
    today = city_today()
    day = lambda n: (today + timedelta(days=n)).isoformat()  # noqa: E731
    ended = program(admin_client, title="Ended", start_date=day(-30), end_date=day(-1))
    late = program(admin_client, title="Late", start_date=day(10), registration_deadline=day(-1))
    last_day = program(admin_client, title="Last day", start_date=day(0), end_date=day(0), registration_deadline=day(0))
    seen = ok(anon_client.get(f"{URL}/public"))
    assert [(p["id"], p["status"]) for p in seen] == [(last_day, "open"), (late, "closed"), (ended, "closed")]
    refused(join(anon_client, ended), 400, "This program has ended")
    ok(join(anon_client, last_day), 201)
    assert [p["status"] for p in ok(admin_client.get(URL))] == ["open", "open", "open"]


@pytest.mark.parametrize(("dates", "field"), [
    ({"end_date": "2099-05-31"}, "end_date"),
    ({"registration_deadline": "2099-06-02"}, "registration_deadline"),
    ({"end_date": "2099-06-10", "registration_deadline": "2099-06-02"}, "registration_deadline"),
])
def test_impossible_program_dates_are_refused(admin_client, dates, field):
    res = admin_client.post(URL, json={"title": "Swim", "start_date": "2099-06-01", **dates})
    assert (res.status_code, res.json()["detail"][0]["loc"][-1]) == (400, field)
    pid = program(admin_client, end_date="2099-06-01", registration_deadline="2099-06-01")
    res = admin_client.patch(f"{URL}/{pid}", json=dates)
    assert (res.status_code, res.json()["detail"][0]["loc"][-1]) == (400, field)


def test_dates_saved_before_they_were_checked_do_not_stop_other_changes(admin_client):
    pid = program(admin_client)
    sql("UPDATE recreation_programs SET end_date = '2099-01-01' WHERE id = %s", pid)
    ok(admin_client.patch(f"{URL}/{pid}", json={"title": "Swimming"}))


def test_my_account_lists_the_registrations_of_its_address(admin_client, api_app):
    parent = sign_up(api_app)
    pid = program(admin_client, capacity=5)
    mine = ok(join(parent, pid, email=parent.user["email"], phone=""), 201)
    ok(join(admin_client, pid, name="Other", email="other@example.com"), 201)

    def listed():
        lists = ok(parent.get("/api/my-account/summary"))["module_lists"]
        return [i for m in lists if m["id"] == "reservations" for i in m["items"]]

    [item] = listed()
    assert (item["title"], item["status"]) == ("Swim", "confirmed")
    assert item["detail"] == f"Sam. Registration {mine['registration_number']}. Fee $25.00 not paid."
    assert item["href"] == f"/reserve/program-{pid}-swim"
    sql("UPDATE program_registrations SET fee_cents = 0 WHERE registration_number = %s", mine["registration_number"])
    [item] = listed()
    assert item["detail"] == f"Sam. Registration {mine['registration_number']}."  # nothing to pay, so nothing is asked for
    ok(agree(admin_client, "PATCH", f"{URL}/{pid}", json={"status": "cancelled"}))
    [item] = listed()
    assert (item["status"], item["href"], item["detail"]) == ("cancelled", "", f"Sam. Registration {mine['registration_number']}.")


def test_confirming_by_email_answers_what_is_left_to_pay(admin_client, anon_client, mail):
    number = program(admin_client)
    made = ok(join(anon_client, number, email="pat@example.com", phone=""), 201)
    link = next(m for m in mail() if "confirm_registration=" in m[2])
    kept = ok(open_link(anon_client, number, link), 201)
    assert (kept["id"], kept["fee_text"], kept["payment_status"]) == (made["id"], "$25.00", "unpaid")


def test_an_account_with_no_verified_address_is_shown_no_registrations(admin_client, anon_client):
    from app.db import pool
    from app.registry.module_parts import AccountPage
    from app.modules.reservations.pages import account_registrations

    ok(join(anon_client, program(admin_client)), 201)  # by phone, so the registration has no address
    with pool.connection() as conn:
        assert account_registrations(AccountPage(conn=conn, user={}, email="", limit=10, offset=0)) == []


def test_a_program_takes_registrations_through_its_deadline_day(admin_client, anon_client):
    last_day, no_limit = program(admin_client, registration_deadline=city_today().isoformat()), program(admin_client)
    shown = {p["id"]: p["status"] for p in ok(anon_client.get(f"{URL}/public"))}
    assert (shown[last_day], shown[no_limit]) == ("open", "open")


def test_a_fee_typed_without_a_dollar_sign_is_shown_as_an_amount(admin_client, api_app, mail):
    parent = sign_up(api_app)
    ok(join(parent, program(admin_client, fee_amount="25"), email=parent.user["email"], phone=""), 201)
    [body] = [text for _, subject, text in mail() if subject.startswith("[DocketHall] Program Registration ")]
    assert "Fee: $25.00 (unpaid)" in body
    lists = ok(parent.get("/api/my-account/summary"))["module_lists"]
    [detail] = [i["detail"] for m in lists if m["id"] == "reservations" for i in m["items"]]
    assert detail.endswith("Fee $25.00 not paid.")


@pytest.mark.parametrize(("start", "after", "subject", "said"), [
    ("confirmed", "cancelled", "Cancelled", "Your registration for Swim is cancelled.\n\nRegistration #: {}\nDo not pay the fee."),
    ("confirmed", "waitlisted", "Waitlisted", "You are on the waitlist for Swim, and have no place now."),
    ("waitlisted", "confirmed", "Confirmed", "You have a place in Swim.\n\nRegistration #: {}\nFee: $25.00 (unpaid)"),
    ("waitlisted", "cancelled", "Cancelled", "Your registration for Swim is cancelled."),
])
def test_a_participant_is_told_of_a_new_status_once(admin_client, mail, start, after, subject, said):
    """Staff used to change it on the roster without telling anybody."""
    made = ok(join(admin_client, program(admin_client), email="sam@example.com"), 201)
    sql("UPDATE program_registrations SET status = %s WHERE id = %s", start, made["id"])
    before = len(mail())
    url, number = f"{URL}/registrations/{made['id']}", made["registration_number"]
    changed = ok(agree(admin_client, "PATCH", url, json={"status": after}))
    assert (changed["status"], changed["told"]) == (after, "sam@example.com was emailed.")
    ((to, title, body),) = mail()[before:]
    assert (to, title) == ("sam@example.com", f"[DocketHall] Program Registration {number} {subject} — Swim")
    assert said.format(number) in body
    again = ok(admin_client.patch(url, json={"status": after, "staff_notes": "Called"}))
    assert (again["told"], len(mail())) == ("", before + 1)


def test_taking_a_place_away_asks_first_and_giving_one_does_not(admin_client, mail):
    number = program(admin_client)
    first = ok(join(admin_client, number, name="Sam", email="sam@example.com"), 201)
    second = ok(join(admin_client, number, name="Kim"), 201)
    url = f"{URL}/registrations/{first['id']}"
    ok(agree(admin_client, "PATCH", url, json={"payment_status": "paid"}))
    asked = question(admin_client.patch(url, json={"status": "cancelled"}))
    assert (asked["title"], asked["because"]) == ("Cancel the registration of Sam?", [
        f"{first['registration_number']}, Swim.", "sam@example.com is emailed that it is cancelled.",
        "The next person on the waitlist gets the place and is emailed at once.",
        "The fee is marked paid, and this does not refund it."])
    asked = question(admin_client.patch(url, json={"status": "waitlisted"}))
    assert (asked["title"], asked["because"][1:]) == ("Move Sam to the waitlist?", [
        "sam@example.com is emailed that they are on the waitlist.",
        "The next person on the waitlist gets the place and is emailed at once."])
    assert (status(first), status(second)) == ("confirmed", "waitlisted")
    other = question(admin_client.patch(f"{URL}/registrations/{second['id']}", json={"status": "cancelled"}))
    assert other["because"][1:] == ["No email address was given or confirmed, so tell them yourself."]
    ok(agree(admin_client, "PATCH", url, json={"status": "cancelled"}))
    sql("UPDATE recreation_programs SET capacity = 2 WHERE id = %s", number)
    assert ok(admin_client.patch(url, json={"status": "confirmed"}))["status"] == "confirmed"


@pytest.mark.parametrize("over", ["status = 'cancelled'", "start_date = CURRENT_DATE - 2", "start_date = CURRENT_DATE - 9, end_date = CURRENT_DATE - 2"])
def test_nobody_is_asked_or_told_about_a_program_that_is_over(admin_client, mail, over):
    number = program(admin_client)
    made = ok(join(admin_client, number, email="sam@example.com"), 201)
    before = len(mail())
    sql(f"UPDATE recreation_programs SET {over} WHERE id = %s", number)
    assert ok(admin_client.patch(f"{URL}/registrations/{made['id']}", json={"status": "waitlisted"}))["told"] == ""
    ok(admin_client.patch(f"{URL}/{number}", json={"status": "cancelled"}))
    asked = question(admin_client.delete(f"{URL}/{number}"))
    assert asked["because"] == ["Its registrations are deleted with it: 1.", "This cannot be undone."]
    ok(agree(admin_client, "DELETE", f"{URL}/{number}"))
    assert len(mail()) == before


def test_a_program_still_counts_on_its_last_day(admin_client, mail):
    from app.db import pool

    number = program(admin_client)
    made = ok(join(admin_client, number, email="sam@example.com"), 201)
    with pool.connection() as conn:
        sql("UPDATE recreation_programs SET start_date = %s WHERE id = %s", city_today(conn), number)
    assert question(admin_client.patch(f"{URL}/registrations/{made['id']}", json={"status": "cancelled"}))["because"][1] == (
        "sam@example.com is emailed that it is cancelled.")


@pytest.mark.parametrize("fee", ["$0.00", "$0.01"])
def test_the_mail_about_a_place_gives_a_fee_only_when_there_is_one(admin_client, mail, fee):
    made = ok(join(admin_client, program(admin_client, fee_amount=fee), email="sam@example.com"), 201)
    sql("UPDATE program_registrations SET status = 'waitlisted' WHERE id = %s", made["id"])
    ok(admin_client.patch(f"{URL}/registrations/{made['id']}", json={"status": "confirmed"}))
    assert ("Fee:" in mail()[-1][2]) is (fee == "$0.01")


def test_a_receipt_goes_out_once_when_a_fee_is_marked_paid(admin_client, mail):
    made = ok(join(admin_client, program(admin_client), email="sam@example.com"), 201)
    receipt = f"[DocketHall] Payment receipt: program registration {made['registration_number']}"
    for change, sent in (({"payment_status": "waived"}, 0), ({"payment_status": "paid"}, 1), ({"payment_status": "paid", "staff_notes": "Cash"}, 1)):
        ok(agree(admin_client, "PATCH", f"{URL}/registrations/{made['id']}", json=change))
        assert [subject for _, subject, _ in mail()].count(receipt) == sent


def test_cancelling_or_deleting_a_program_says_how_many_are_told(admin_client, mail):
    number = program(admin_client, capacity=5)
    for name, email in (("Sam", "sam@example.com"), ("Kim", "kim@example.com"), ("Lee", "")):
        ok(join(admin_client, number, name=name, email=email), 201)
    before = len(mail())
    told = "2 people are emailed that it is cancelled. 1 gave no email address, so tell them yourself."
    asked = question(admin_client.patch(f"{URL}/{number}", json={"status": "cancelled"}))
    assert (asked["title"], asked["because"]) == ("Cancel the program “Swim”?", ["Registrations on its roster: 3.", told])
    asked = question(admin_client.delete(f"{URL}/{number}"))
    assert asked["because"] == ["Its registrations are deleted with it: 3.", told, "This cannot be undone."]
    ok(agree(admin_client, "DELETE", f"{URL}/{number}"))
    assert [(to, title.split(":")[0]) for to, title, _ in mail()[before:]] == [
        ("sam@example.com", "[DocketHall] Program Cancelled"), ("kim@example.com", "[DocketHall] Program Cancelled")]


@pytest.mark.parametrize("state", ["open", "closed"])
def test_reopening_a_program_tells_those_who_were_told_of_the_cancellation(admin_client, anon_client, mail, state):
    number = program(admin_client, capacity=4)
    elsewhere = ok(join(anon_client, program(admin_client)), 201)
    held, paid, by_hand, unopened, waiting, last, unreachable = (
        ok(join(anon_client, number, name, email), 201) for name, email in (
            ("Ann", "ann@example.com"), ("Bo", "bo@example.com"), ("Gus", "gus@example.com"), ("Cy", "cy@example.com"),
            ("Di", "di@example.com"), ("Eve", "eve@example.com"), ("Flo", "")))
    sql("UPDATE program_registrations SET confirm_expires_at = NULL, contact_verified = TRUE WHERE id <> %s", unopened["id"])
    sql("UPDATE program_registrations SET payment_status = 'paid' WHERE id = %s", paid["id"])  # online, which leaves the hold
    ok(agree(admin_client, "PATCH", f"{URL}/registrations/{by_hand['id']}", json={"payment_status": "paid"}))
    ok(agree(admin_client, "PATCH", f"{URL}/{number}", json={"status": "cancelled"}))
    expire(held)
    link_unopened(unopened)
    sql("UPDATE program_registrations SET hold_expires_at = now() + interval '1 day' WHERE id = %s", elsewhere["id"])
    before = len(mail())
    asked = question(admin_client.patch(f"{URL}/{number}", json={"status": state}))
    assert (asked["title"], asked["because"]) == ("Reopen the program “Swim”?", [
        "Registrations on its roster: 6.",
        "5 people are emailed that it takes place after all. 1 gave no email address, so tell them yourself."])
    assert (status(held), status(unopened), len(mail())) == ("confirmed", "confirmed", before)

    ok(agree(admin_client, "PATCH", f"{URL}/{number}", json={"status": state}))
    assert [status(r) for r in (held, paid, by_hand, unopened, waiting, last, unreachable)] == [
        "confirmed", "confirmed", "confirmed", "cancelled", "confirmed", "waitlisted", "waitlisted"]
    after_all = "The city had cancelled this program. It now takes place after all, starting 1 Jun 2099."
    keep = "Your spot is held for 7 days. Pay the fee online or at City Hall to keep it."
    sent = {to: (subject.split(":")[0], after_all in body, keep in body) for to, subject, body in mail()[before:]}
    assert len(mail()) - before == len(sent) == 5
    assert sent.pop("di@example.com")[0] == "[DocketHall] Waitlist Spot Open"
    assert {to: told[1:] for to, told in sent.items()} == {
        "ann@example.com": (True, True), "bo@example.com": (True, False), "gus@example.com": (True, False), "eve@example.com": (True, False)}
    left = "SELECT round(extract(epoch FROM hold_expires_at - now()) / 86400) FROM program_registrations WHERE id = %s"
    assert [sql(left, r["id"])[0] for r in (held, by_hand, elsewhere)] == [7, None, 1]


def test_a_reopened_program_reminds_those_who_have_not_opened_their_link(admin_client, anon_client, mail):
    number = program(admin_client)
    ok(join(anon_client, number, "Ann", "ann@example.com"), 201)
    ok(agree(admin_client, "PATCH", f"{URL}/{number}", json={"status": "cancelled"}))
    ok(agree(admin_client, "PATCH", f"{URL}/{number}", json={"status": "open"}))
    to, _, body = mail()[-1]
    assert to == "ann@example.com" and "is held for" not in body
    assert "Open the link in the email that you got when you registered to keep it." in body


def test_reopening_a_program_gives_out_the_places_that_became_free(admin_client, anon_client, mail):
    number = program(admin_client)
    first, second = (ok(join(anon_client, number, name, f"{name}@example.com".lower()), 201) for name in ("Ann", "Bo"))
    ok(agree(admin_client, "PATCH", f"{URL}/{number}", json={"status": "cancelled"}))
    ok(agree(admin_client, "PATCH", f"{URL}/registrations/{first['id']}", json={"status": "cancelled"}))
    changed = ok(agree(admin_client, "PATCH", f"{URL}/{number}", json={"status": "open"}))
    assert (changed["promoted_registration_numbers"], status(second)) == ([second["registration_number"]], "confirmed")


@pytest.mark.parametrize("over", [{}, {"start_date": "2020-01-01"}])
def test_a_program_that_nobody_counts_on_is_reopened_without_a_question(admin_client, mail, over):
    number = program(admin_client)
    if over:  # it is over, so its roster is history
        enroll(number, 1)
    sql("UPDATE recreation_programs SET status = 'cancelled' WHERE id = %s", number)
    assert ok(admin_client.patch(f"{URL}/{number}", json={"status": "open", **over}))["status"] == "open"
    assert mail() == []


def test_a_program_nobody_joined_is_cancelled_without_a_question(admin_client):
    number = program(admin_client)
    enroll(program(admin_client), 1)
    assert ok(admin_client.patch(f"{URL}/{number}", json={"status": "cancelled"}))["status"] == "cancelled"
    assert question(admin_client.delete(f"{URL}/{number}"))["because"] == ["This cannot be undone."]


@pytest.mark.parametrize("verified", [True, False])
def test_whoever_let_a_place_run_out_is_told_at_an_address_they_confirmed(admin_client, anon_client, mail, verified):
    made = ok(join(admin_client, program(admin_client), email="sam@example.com"), 201)
    sql("UPDATE program_registrations SET contact_verified = %s, hold_expires_at = now() - interval '1 minute', confirmed_at = NULL WHERE id = %s",
        verified, made["id"])
    before = len(mail())
    ok(anon_client.get(f"{URL}/public"))
    assert status(made) == "cancelled"
    said = f"Your registration for Swim is cancelled.\nIt was not paid or confirmed in time.\n\nRegistration #: {made['registration_number']}\n"
    assert [said in body for _, _, body in mail()[before:]] == [True] * verified


@pytest.mark.parametrize(("fee", "says"), [("$25.00", "Do not pay the fee."), ("Free", "")])
def test_deleting_a_program_links_to_a_page_that_is_still_there(admin_client, mail, fee, says):
    number = program(admin_client, fee_amount=fee)
    made = ok(join(admin_client, number, email="sam@example.com"), 201)
    before = len(mail())
    ok(agree(admin_client, "DELETE", f"{URL}/{number}"))
    ((to, _subject, body),) = mail()[before:]
    assert (to, "Do not pay the fee." in body) == ("sam@example.com", bool(says))
    assert made["registration_number"] in body and "/reserve" in body and f"program-{number}" not in body


@pytest.mark.parametrize(("typed", "status"), [("0", 201), ("18 months", 201), ("", 201), ("1000", 422), ("-1", 422), ("nine", 422)])
def test_an_age_starts_with_a_number(admin_client, anon_client, typed, status):
    assert join(anon_client, program(admin_client), participant_age=typed).status_code == status
