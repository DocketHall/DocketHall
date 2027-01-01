"""What a citation says on paper, and what a hearing that changes it shows and sends."""
from datetime import date

import json

import pytest

from tests.support.payments import make_bill, ok, sql
from tests.support.permits import pdf_text
from tests.support.questions import agree

SITE = "https://city.example"
TWO_CHARGES = [{"label": "Overnight parking", "amount": "$60.00"}, {"label": "Posting fee", "amount": "$5.00"}]


@pytest.fixture()
def sent(monkeypatch):
    mail = []
    monkeypatch.setattr(
        "app.messages.mail.send_direct_email",
        lambda to, subject, body, **kw: mail.append({"to": to, "subject": subject, "body": body, **kw}),
    )
    return mail


def bill(admin, **over) -> dict:
    return make_bill(admin, **{"amount_due": "$65.00", "line_items": TWO_CHARGES, **over})


def patch(admin, made, **changes) -> dict:
    return ok(agree(admin, "PATCH", f"/api/payments/bills/{made['id']}", json=changes))


def contest(anon, made, **contact):
    ok(anon.post("/api/payments/public/bills/contest", json={
        "reference_number": made["reference_number"], "verify": "payer", "reason": "Not my car", **contact}))


def paper(admin, made) -> str:
    res = admin.get(f"/api/payments/bills/{made['id']}/receipt.pdf")
    assert res.status_code == 200, res.text
    return pdf_text(res.content)


def extra_lines(saved) -> list[tuple[str, str]]:
    return [(line["label"], line["amount"]) for line in saved["line_items"][len(TWO_CHARGES):]]


def test_a_citation_reduced_at_a_hearing_shows_the_reduction_so_the_figures_add_up(admin_client):
    made = bill(admin_client)
    patch(admin_client, made, dispute_status="contested")
    saved = patch(admin_client, made, dispute_status="upheld", amount_due="40")
    assert extra_lines(saved) == [("Reduced at hearing", "-$25.00")]
    assert "Reducedathearing-$25.00TotalBilled$40.00" in paper(admin_client, made)


@pytest.mark.parametrize(("status", "amount", "line"), [
    ("", "40", ("Adjustment", "-$25.00")),
    ("upheld", "75", ("Adjustment", "$10.00")),
])
def test_other_changes_to_a_total_are_called_adjustments(admin_client, status, amount, line):
    saved = patch(admin_client, bill(admin_client), dispute_status=status, amount_due=amount)
    assert extra_lines(saved) == [line]


def test_charges_that_already_add_up_get_no_extra_line(admin_client):
    assert bill(admin_client)["line_items"] == TWO_CHARGES
    assert make_bill(admin_client)["line_items"] == []


def test_a_stored_credit_line_counts_as_money_off():
    from app.payments.bill_fields import _charge_lines

    # Staff cannot type one, but a bill may already hold one.
    lines = [{"label": "Fine", "amount": "$50.00"}, {"label": "Early payment", "amount": "-$10.00"}]
    assert _charge_lines({"bill_type": "citation", "amount_due_cents": 4000, "line_items": lines, "dispute_status": ""}, with_carried=False) == lines


def test_lines_that_are_not_meant_to_add_up_are_left_alone(admin_client):
    made = bill(admin_client, bill_type="utility")  # its total carries a balance that is not a line
    assert patch(admin_client, made, amount_due="40")["line_items"] == made["line_items"]


def test_a_stored_line_with_no_amount_is_left_alone(admin_client):
    made = bill(admin_client)  # staff can no longer save such a line, but an older bill may hold one
    lines = [{"label": "See the note of the officer", "amount": ""}]
    sql("UPDATE municipal_bills SET line_items = %s::jsonb WHERE id = %s", json.dumps(lines), made["id"])
    assert patch(admin_client, made, amount_due="40")["line_items"] == lines


def test_the_decision_email_says_the_new_amount_and_what_staff_wrote(admin_client, anon_client, sent):
    made = bill(admin_client, payer_email="owner@example.com")
    contest(anon_client, made, contact_email="pat@example.com")
    sent.clear()
    patch(admin_client, made, dispute_status="upheld", amount_due="40",
          dispute_notes="Resident: Not my car\nDecision: The sign was hard to read.")
    [mail] = sent
    ref = made["reference_number"]
    assert (mail["to"], mail["subject"], mail["link_path"]) == (
        ["pat@example.com"], f"Decision on your contest: {ref}", f"/pay?ref={ref}")
    assert f"Citation {ref} was upheld: it still stands." in mail["body"]
    assert "The amount was reduced from $65.00 to $40.00." in mail["body"]
    assert "Notes from the city:\nThe sign was hard to read." in mail["body"]
    assert "Not my car" not in mail["body"]
    patch(admin_client, made, dispute_status="upheld")
    assert len(sent) == 1


@pytest.mark.parametrize(("changes", "said", "unsaid"), [
    ({"dispute_status": "upheld"}, "upheld", ("amount was", "Notes from")),
    ({"dispute_status": "upheld", "dispute_notes": "Not my car"}, "upheld", ("Not my car", "Notes from")),
    ({"dispute_status": "upheld", "amount_due": "75"}, "amount was changed from $65.00 to $75.00", ("reduced",)),
    ({"dispute_status": "dismissed", "amount_due": "40"}, "was dismissed.", ("amount was",)),
    ({"dispute_status": "waived", "dispute_notes": " First offense "}, "was waived.\n\nNotes from the city:\nFirst offense", ()),
])
def test_what_the_decision_email_leaves_out(admin_client, anon_client, sent, changes, said, unsaid):
    made = bill(admin_client, payer_email="owner@example.com")
    contest(anon_client, made, contact_phone="651-555-0100")
    sent.clear()
    patch(admin_client, made, **changes)
    [mail] = sent
    assert mail["to"] == ["owner@example.com"]
    assert said in mail["body"]
    assert not [words for words in unsaid if words in mail["body"]]


def test_a_bill_nobody_contested_announces_no_decision(admin_client, sent):
    made = bill(admin_client, payer_email="owner@example.com")
    sent.clear()  # the notice of the new citation
    patch(admin_client, made, dispute_status="dismissed")
    assert sent == []


def test_a_contested_bill_that_is_not_a_citation_is_called_a_bill(admin_client, sent):
    made = bill(admin_client, bill_type="license", payer_email="owner@example.com")
    sent.clear()  # the notice of the new bill
    patch(admin_client, made, dispute_status="contested")
    assert sent == []
    patch(admin_client, made, dispute_status="upheld")
    assert f"Bill {made['reference_number']} was upheld" in sent[0]["body"]


@pytest.fixture()
def city(admin_client, monkeypatch):
    monkeypatch.setenv("APP_BASE_URL", SITE)
    ok(admin_client.put("/api/branding", json={"office_address": "1 Town Sq\nOakridge", "office_phone": "651-555-0100"}))


def citation(admin, **over) -> dict:
    return bill(admin, description="Parked overnight on Elm Street", service_address="12 Elm St", **over)


def test_a_citation_paper_says_who_what_when_and_how_to_pay_or_contest(admin_client, city):
    from app.values.civic_time import city_today

    made = citation(admin_client, due_date="2031-02-03")
    text = paper(admin_client, made)
    today: date = city_today()
    for words in (
        f"DateIssued{today.day}{today:%b%Y}", "IssuedToPatPayer", "DueDate3Feb2031", "ViolationParkedovernightonElmStreet",
        "HowtoPay", f"Topayonline,goto{SITE}/citations", made["reference_number"],
        "CityHall(1TownSqOakridge,651-555-0100)", "HowtoContest", "thenselectContest",
    ):
        assert words.replace(" ", "") in text, words


def test_the_copy_the_public_opens_explains_itself_without_the_name(admin_client, anon_client, city):
    made = citation(admin_client)
    res = anon_client.get(f"/api/payments/public/bills/{made['reference_number']}/receipt.pdf", params={"verify": "12"})
    assert res.status_code == 200, res.text
    text = pdf_text(res.content)
    assert "ViolationParkedovernight" in text and "HowtoContest" in text and "DateIssued" in text
    assert "PatPayer" not in text


def test_a_paid_citation_asks_for_nothing(admin_client, city):
    made = citation(admin_client)
    ok(admin_client.post(f"/api/payments/bills/{made['id']}/record-payment", json={"payment_amount": "10.00"}))
    assert "HowtoPay" in paper(admin_client, made)  # part is still owed
    ok(admin_client.post(f"/api/payments/bills/{made['id']}/record-payment", json={"payment_amount": "55.00"}))
    text = paper(admin_client, made)
    assert "HowtoPay" not in text and "HowtoContest" not in text


def test_only_a_citation_explains_how_to_contest(admin_client, city):
    text = paper(admin_client, citation(admin_client, bill_type="license"))
    assert "BilledToPatPayer" in text and "DescriptionParkedovernight" in text
    assert "HowtoPay" not in text and "Violation" not in text


def test_a_contested_citation_points_to_city_hall(admin_client, city):
    made = citation(admin_client)
    patch(admin_client, made, dispute_status="contested")
    text = paper(admin_client, made)
    assert "Acontestofthiscitationisonrecord" in text and "selectContest" not in text


def test_a_city_without_online_contests_or_online_lookup_does_not_offer_them(admin_client, city, monkeypatch):
    made = citation(admin_client)
    monkeypatch.setattr("app.modules.citations.papers.is_feature_enabled", lambda *_: False)
    text = paper(admin_client, made)
    assert "Topayonline" in text and "selectContest" not in text and "contactCityHall" in text
    monkeypatch.setattr("app.modules.citations.papers.is_public_card_enabled", lambda _: False)
    text = paper(admin_client, made)
    assert "Topayonline" not in text and "HowtoPay" in text


def test_a_city_with_no_address_entered_still_says_where_to_go(admin_client):
    sql("UPDATE site_settings SET office_address = '', office_phone = ''")
    assert "contactCityHall.Givecitationnumber" in paper(admin_client, citation(admin_client))


def test_a_bill_with_no_creation_time_prints_no_issue_date():
    from app.payments.bill_pdfs import _issued_on

    assert _issued_on(None, {"created_at": None}) == ""
