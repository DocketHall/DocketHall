"""An uploaded PDF or picture has to open, not only start the way its kind does."""

import io

import pytest
from fastapi import HTTPException
from PIL import Image, ImageFile
from pypdf import PdfWriter

from app.processes import picture_process, picture_worker, separate_process
from app.storage import COMPLAINT_FILE, validate_document_upload
from tests.support.payments import ok
from tests.support.pdf_files import small_pdf
from tests.support.permits import make_contractor, stored_files


def picture(kind: str, size=(64, 48)) -> bytes:
    out = io.BytesIO()
    Image.effect_noise(size, 100).convert("RGB").save(out, format=kind)
    return out.getvalue()


def written(writer: PdfWriter) -> bytes:
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def refused(name: str, raw: bytes) -> HTTPException:
    with pytest.raises(HTTPException) as caught:
        validate_document_upload(name, raw, kind=COMPLAINT_FILE)
    return caught.value


@pytest.mark.parametrize("raw", [
    b"%PDF-1.4\n%%EOF", b"%PDF-1.7\nnot really a PDF", small_pdf()[:40], written(PdfWriter()),
], ids=["nothing inside", "junk", "cut short", "no pages"])
def test_a_damaged_pdf_is_refused(raw):
    error = refused("coi.pdf", raw)
    assert error.status_code == 400 and "PDF is damaged" in error.detail


def test_a_pdf_locked_with_a_password_is_taken():
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    writer.encrypt("open sesame")
    assert validate_document_upload("coi.pdf", written(writer), kind=COMPLAINT_FILE) == "application/pdf"


@pytest.mark.parametrize(("name", "kind"), [("a.png", "PNG"), ("a.jpg", "JPEG"), ("a.jpeg", "JPEG"), ("a.gif", "GIF"), ("a.webp", "WEBP")])
def test_a_picture_cut_short_is_refused(name, kind, monkeypatch):
    monkeypatch.setattr(ImageFile, "LOAD_TRUNCATED_IMAGES", True)  # as WeasyPrint leaves it
    whole = picture(kind)
    assert validate_document_upload(name, whole, kind=COMPLAINT_FILE).startswith("image/")
    error = refused(name, whole[: len(whole) // 2])
    assert error.status_code == 400 and "picture is damaged" in error.detail
    assert ImageFile.LOAD_TRUNCATED_IMAGES is True


@pytest.mark.parametrize("size", [(1, 1), (8, 4), (2000, 3)])
def test_a_small_or_narrow_picture_is_taken(size):
    assert validate_document_upload("a.jpg", picture("JPEG", size), kind=COMPLAINT_FILE) == "image/jpeg"


def flat_png(size) -> bytes:
    """A picture of one colour, which compresses to a few kilobytes however large it is."""
    out = io.BytesIO()
    Image.new("1", size).save(out, format="PNG")
    return out.getvalue()


@pytest.fixture
def decoded(monkeypatch):
    """The sizes of the pictures that Pillow decoded."""
    sizes = []
    for cls in (Image.Image, ImageFile.ImageFile):
        def spy(self, _load=cls.load):
            sizes.append(self.size)
            return _load(self)
        monkeypatch.setattr(cls, "load", spy)
    return sizes


@pytest.mark.parametrize("size", [(10_001, 1), (1, 10_001), (5_001, 5_001)], ids=["too wide", "too tall", "too many pixels"])
def test_a_small_file_of_a_huge_picture_is_refused_without_being_decoded(size, decoded):
    raw = flat_png(size)
    assert len(raw) < 100_000
    error = refused("photo.png", raw)
    assert error.status_code == 400 and "too large" in error.detail
    decoded.clear()  # making the file decoded it
    with pytest.raises(ValueError, match="maximum allowed size"):
        picture_worker.check(raw, picture_process.MAX_IMAGE_PIXELS, picture_process.MAX_IMAGE_DIMENSION)
    assert size not in decoded


@pytest.mark.parametrize("size", [(10_000, 1), (1, 10_000), (5_000, 5_000)], ids=["widest", "tallest", "most pixels"])
def test_a_picture_at_the_limit_is_taken(size, decoded):
    raw = flat_png(size)
    assert validate_document_upload("photo.png", raw, kind=COMPLAINT_FILE) == "image/png"
    decoded.clear()  # making the file decoded it
    picture_worker.check(raw, picture_process.MAX_IMAGE_PIXELS, picture_process.MAX_IMAGE_DIMENSION)
    assert size in decoded


def test_a_busy_server_says_so_and_does_not_call_the_file_damaged(monkeypatch):
    def busy(*_, **__):
        raise separate_process.PdfJobError("The server is busy with other PDFs.", 503)

    monkeypatch.setattr(separate_process, "run_job", busy)
    error = refused("coi.pdf", small_pdf())
    assert (error.status_code, error.detail) == (503, "The server is busy with other PDFs.")


def test_damaged_proof_of_insurance_is_not_kept(admin_client):
    contractor = make_contractor(admin_client)["id"]
    before = stored_files()
    url = f"/api/permits/contractors/{contractor}/coi"
    res = admin_client.post(url, files={"file": ("coi.pdf", b"%PDF-1.4\n%%EOF", "application/pdf")})
    assert res.status_code == 400 and "damaged" in res.json()["detail"]
    assert stored_files() == before
    ok(admin_client.post(url, files={"file": ("coi.pdf", small_pdf(), "application/pdf")}), 201)


def test_what_the_reader_of_a_sent_pdf_calls_readable():
    """One that no password is needed for is looked into: it has to have a page."""
    from app.pdf import document_worker

    locked, open_to_all = PdfWriter(), PdfWriter()
    locked.add_blank_page(width=100, height=100)
    locked.encrypt("open sesame")
    open_to_all.encrypt(user_password="", owner_password="owner only")
    answers = [document_worker.readable(raw)[0] for raw in (
        written(locked), small_pdf(), written(open_to_all), written(PdfWriter()),
    )]
    assert answers == [True, True, False, False]
