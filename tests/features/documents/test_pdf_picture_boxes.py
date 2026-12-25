"""A picture's tag must say where the picture is, or a viewer that reflows the page shows the wrong piece of it."""

import io

import pymupdf
from pypdf import PdfReader

from app.pdf.ua import qr_img_html, render_pdf_ua
from tests.support import pdf_structure as structure


def test_the_box_of_a_figure_holds_its_picture():
    body = f"<p>Words</p><p style='margin-left: 100pt'>{qr_img_html('https://example.gov/a', 'QR code to a page')}</p>"
    data = render_pdf_ua("Sample", body)
    boxes = [
        [float(value) for value in element["/A"]["/BBox"]]
        for element, _, _ in structure.elements(PdfReader(io.BytesIO(data)))
        if element.get("/S") == "/Figure"
    ]
    with pymupdf.open(stream=data, filetype="pdf") as pdf:
        page = pdf[0]
        drawn = [pymupdf.Rect(picture["bbox"]) * ~page.transformation_matrix for picture in page.get_image_info()]
    assert len(boxes) == len(drawn) == 1
    assert all(abs(said - shown) < 0.5 for said, shown in zip(boxes[0], drawn[0], strict=True))
