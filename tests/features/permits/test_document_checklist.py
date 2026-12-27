"""The documents a permit asks for, and checking each off as it arrives."""

import uuid
from tests.support.pdf_files import small_pdf
from tests.support.questions import agree

PDF = ("plan.pdf", small_pdf(), "application/pdf")


def _use(admin, **fields):
    tag = uuid.uuid4().hex[:8]
    ptype = admin.post("/api/permits/admin/types", json={"name": f"Type {tag}"})
    assert ptype.status_code == 201, ptype.text
    return admin.post("/api/permits/admin/uses", json={"permit_type_id": ptype.json()["id"], "name": f"Use {tag}", **fields})


def _apply(client, use):
    res = client.post("/api/permits", json={
        "permit_type_id": use["permit_type_id"], "permit_use_id": use["id"], "applicant_name": "Pat Builder",
        "applicant_email": "pat@example.com", "property_address": "1 Elm St", "accepted_terms": True,
    })
    assert res.status_code == 201, res.text
    return res.json()


def test_each_document_is_checked_off_by_its_own_file(admin_client, applicant_client):
    use = _use(admin_client, requires_plans=True, extra_documents=[
        {"name": "Drainage Plan", "note": "Show where water goes."}, {"name": "Neighbor Letters", "required": False},
    ]).json()
    permit = _apply(applicant_client, use)
    assert permit["missing_documents"] == ["Design Plans", "Drainage Plan"]
    url = f"/api/permits/{permit['id']}/documents"

    res = applicant_client.post(url, data={"checklist_item": "drainage plan"}, files={"file": PDF})
    assert res.status_code == 201, res.text
    checked = {d["name"]: d["done"] for d in res.json()["document_checklist"]}
    assert checked == {"Design Plans": False, "Drainage Plan": True, "Neighbor Letters": False}
    assert res.json()["missing_documents"] == ["Design Plans"]


def test_a_file_cannot_answer_a_document_that_is_not_listed(admin_client, applicant_client):
    permit = _apply(applicant_client, _use(admin_client).json())
    res = applicant_client.post(f"/api/permits/{permit['id']}/documents", data={"checklist_item": "Drainage Plan"}, files={"file": PDF})
    assert res.status_code == 400


def test_a_document_cannot_be_listed_twice(admin_client):
    for names in (["Drainage Plan", "drainage  plan"], ["Design Plans"], [" "]):
        res = _use(admin_client, extra_documents=[{"name": n} for n in names])
        assert res.status_code == 422, (names, res.text)


def test_a_checklist_survives_a_backup_and_restore(admin_client):
    use = _use(admin_client, extra_documents=[{"name": "Drainage Plan"}]).json()
    bare = _use(admin_client).json()
    archive = admin_client.get("/api/backup/export")
    assert archive.status_code == 200, archive.text
    res = agree(admin_client, "POST", "/api/backup/import", files={"file": ("backup.zip", archive.content, "application/zip")})
    assert res.status_code == 200, res.text
    listed = {u["id"]: u["extra_documents"] for u in admin_client.get("/api/permits/public/catalog").json()["uses"]}
    assert listed[use["id"]] == [{"name": "Drainage Plan", "required": True, "note": ""}]
    assert listed[bare["id"]] == []
