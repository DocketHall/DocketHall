"""Every form field needs a label, also one inside a group of fields."""

import io

import pytest
from pypdf import PdfWriter
from pypdf.generic import ArrayObject, DictionaryObject, NameObject, TextStringObject

from app.pdf.check import check_pdf_compliance


def _field(writer: PdfWriter, *, name: str = "", label: str = "", kids: list | None = None):
    field = DictionaryObject()
    for key, value in (("/T", name), ("/TU", label)):
        if value:
            field[NameObject(key)] = TextStringObject(value)
    if kids:
        field[NameObject("/Kids")] = ArrayObject(kids)
    return writer._add_object(field)


def _forms_result(make) -> str:
    writer = PdfWriter()
    writer.add_blank_page(200, 200)
    form = DictionaryObject({NameObject("/Fields"): ArrayObject([make(writer)])})
    writer.root_object[NameObject("/AcroForm")] = form
    out = io.BytesIO()
    writer.write(out)
    return next(c["status"] for c in check_pdf_compliance(out.getvalue())["checks"] if c["id"] == "forms")


@pytest.mark.parametrize(("make", "expected"), [
    pytest.param(lambda w: _field(w, name="group", label="Applicant", kids=[
        _field(w, name="inner", kids=[_field(w, name="street")])]), "fail", id="unlabeled deep in groups"),
    pytest.param(lambda w: _field(w, name="group", kids=[_field(w, name="street", label="Street")]), "pass",
                 id="labeled field in an unlabeled group"),
    pytest.param(lambda w: _field(w, name="choice", label="Yes or no", kids=[_field(w), _field(w)]), "pass",
                 id="one labeled field drawn twice"),
    pytest.param(lambda w: _field(w, name="choice", kids=[_field(w), _field(w)]), "fail",
                 id="one unlabeled field drawn twice"),
    pytest.param(lambda w: _field(w, name="group", kids=[_field(w, name=f"f{n}", label="Box") for n in range(5000)]),
                 "warn", id="more fields than are checked"),
])
def test_form_fields_in_groups_are_checked(make, expected):
    assert _forms_result(make) == expected
