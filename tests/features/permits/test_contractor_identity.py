"""Each contractor license number belongs to one registration, whatever the letter case."""
import uuid

import pytest

from tests.support.payments import ok
from tests.support.questions import agree


def _add(admin) -> dict:
    tag = uuid.uuid4().hex[:8]
    body = {"license_number": f"LIC-{tag}", "business_name": f"Builders {tag}"}
    return ok(admin.post("/api/permits/contractors", json=body), 201)


def test_staff_cannot_give_a_license_number_of_another_in_other_letter_case(admin_client):
    first, second = _add(admin_client), _add(admin_client)
    url = f"/api/permits/contractors/{second['id']}"
    res = admin_client.patch(url, json={"license_number": first["license_number"].lower()})
    assert res.status_code == 409, res.text
    own = ok(admin_client.patch(url, json={"license_number": second["license_number"].lower()}))
    assert own["license_number"] == second["license_number"].lower()


def test_a_contractor_cannot_take_a_license_number_in_other_letter_case(admin_client, applicant_client):
    other = _add(admin_client)
    tag = uuid.uuid4().hex[:8]
    mine = applicant_client.get("/api/permits/contractors/mine").json()["contractor"]
    if not mine:
        body = {"license_number": f"OWN-{tag}", "business_name": f"Own {tag}"}
        ok(applicant_client.post("/api/permits/contractors/mine", json=body), 201)
    res = agree(applicant_client, "PATCH", "/api/permits/contractors/mine", json={"license_number": other["license_number"].lower()})
    assert res.status_code == 409, res.text
    for field in ("license_number", "business_name"):
        res = applicant_client.patch("/api/permits/contractors/mine", json={field: "  "})
        assert res.status_code == 422, (field, res.text)


@pytest.mark.parametrize("field", ["license_number", "business_name"])
def test_staff_cannot_blank_what_names_a_contractor(admin_client, field):
    contractor = _add(admin_client)
    res = admin_client.patch(f"/api/permits/contractors/{contractor['id']}", json={field: "  "})
    assert res.status_code == 422, res.text
