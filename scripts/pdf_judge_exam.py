"""PDFs with a known fault each, and good ones, mixed among the samples the AI judge reads.

The judge is not told which files these are. If it passes a faulty file on that file's criterion, its answers for
that criterion do not count. Each fault is one that only a reader can find, so most would get past the scripts.
Needs WeasyPrint and Pillow, which the API's test image has. Every word here is made up.
"""
from __future__ import annotations

import base64
import io
import pathlib
import sys

from PIL import Image, ImageDraw
from weasyprint import HTML

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT / "api") not in sys.path:
    sys.path.append(str(ROOT / "api"))
from app.pdf.ua import render_pdf_ua  # noqa: E402

HEAD = '<p>City of Oakridge<br>1 Town Sq · Oakridge, MN 55000</p>'


def _png(picture: Image.Image) -> str:
    out = io.BytesIO()
    picture.save(out, "PNG")
    return "data:image/png;base64," + base64.b64encode(out.getvalue()).decode()


def _chart() -> str:
    picture = Image.new("RGB", (400, 200), "white")
    draw = ImageDraw.Draw(picture)
    for number, (name, value) in enumerate((("Roads", 120), ("Parks", 60), ("Water", 160))):
        draw.rectangle((40 + number * 120, 180 - value, 100 + number * 120, 180), fill="#1e3a8a")
        draw.text((55 + number * 120, 185), name, fill="black")
    return _png(picture)


def _words_picture() -> str:
    picture = Image.new("RGB", (520, 120), "#f1f5f9")
    draw = ImageDraw.Draw(picture)
    for number, line in enumerate(("City Hall hours: Monday to Friday, 8:00 to 4:30.",
                                   "Closed on all holidays. Bring two forms of identification.")):
        draw.text((12, 30 + number * 30), line, fill="black", font_size=18)
    return _png(picture)


def _doc(title: str, body: str, css: str = "") -> bytes:
    return render_pdf_ua(title, (f"<style>{css}</style>" if css else "") + body)


def _foreign(title: str, body: str) -> bytes:
    """Marked as English, whatever the words are."""
    page = f'<html lang="en"><head><title>{title}</title></head><body>{body}</body></html>'
    return HTML(string=page).write_pdf(pdf_variant="pdf/ua-1")


def _page(title: str, more: str) -> str:
    return f"{HEAD}<h1>{title}</h1>{more}"


def _fees(heading: str) -> str:
    return (f"<h2>{heading}</h2><table><caption>Yearly fees</caption><tr><th scope='col'>Animal</th><th scope='col'>Fee</th></tr>"
            "<tr><th scope='row'>Dog</th><td>$12.00</td></tr><tr><th scope='row'>Cat</th><td>$8.00</td></tr></table>")


def _overdue(marked: str) -> str:
    rows = "".join(
        f"<tr><th scope='row'>{bill}</th><td style='color:{color}'>$40.00{word}</td></tr>"
        for bill, color, word in (("Water", "#b91c1c", marked), ("Sewer", "#0f172a", ""), ("Trash", "#b91c1c", marked))
    )
    note = "Overdue amounts are marked with the word." if marked else "Amounts in red are overdue."
    return f"<p>{note}</p><table><caption>Your bills</caption><tr><th scope='col'>Bill</th><th scope='col'>Amount</th></tr>{rows}</table>"


def _bars(color: str) -> str:
    bars = "".join(
        f"<tr><th scope='row'>{name}</th><td><div style='height:10pt;width:{wide}pt;background:{color}'></div></td></tr>"
        for name, wide in (("Roads", 220), ("Parks", 90), ("Water", 300))
    )
    return f"<p>The longer the bar, the more is spent.</p><table><caption>Spending by department</caption>{bars}</table>"


def _list_links(size: int, gap: int) -> str:
    links = "".join(
        f"<a style='font-size:{size}pt;margin-right:{gap}pt' href='https://example.gov/minutes/{year}' title='Minutes of {year}'>{year}</a>"
        for year in (2023, 2024, 2025)
    )
    return f"<p>Minutes by year</p><p style='font-size:{size}pt'>{links}</p>"


def files() -> list[tuple[str, str, bool, bytes]]:
    """(name, criterion, is it good, the PDF)."""
    picture = "<img style='width:300pt' src='{}' alt='{}'>"
    # Moved on the page after it was laid out, so that the tags keep the order it was written in
    signs = (
        "<p style='position:relative;top:22pt'>Signature of the Clerk</p>"
        "<p style='position:relative;top:-22pt'>Attested by the Clerk</p>"
    )
    steps = (
        "<p style='position:relative;top:44pt'>3. Mail the form to City Hall.</p><p>2. Sign the form.</p>"
        "<p style='position:relative;top:-44pt'>1. Fill in every line of the form.</p>"
    )
    boxes = "<div style='display:flex;gap:30pt'><div style='border:1pt solid #1e3a8a;padding:8pt'><h2>Mayor</h2><p>Signed by Pat Lee</p></div>" \
        "<div style='border:1pt solid #1e3a8a;padding:8pt'><h2>Clerk</h2><p>Signed by Sam Roe</p></div></div>"
    heading = "Holiday pickup schedule"
    late = "<p>Pickup is one day later in the weeks of Thanksgiving and Christmas.</p>"
    spanish = (
        "<p>La recogida de basura es un día más tarde durante las semanas de Acción de Gracias y de Navidad. "
        "Deje los contenedores en la acera antes de las siete de la mañana.</p>"
    )
    made = [
        ("chart-poor", "1.1.1", False, _doc("Spending by department", _page("Spending by department", picture.format(_chart(), "A chart")))),
        ("chart-good", "1.1.1", True, _doc("Spending by department", _page(
            "Spending by department", picture.format(_chart(), "Bar chart of spending: Water the most, then Roads, then Parks")))),
        ("heading-poor", "1.3.1", False, _doc("Trash and recycling", _page(
            "Trash and recycling", f"<p style='font-size:16pt;font-weight:bold'>{heading}</p>{late}"))),
        ("heading-good", "1.3.1", True, _doc("Trash and recycling", _page("Trash and recycling", f"<h2>{heading}</h2>{late}"))),
        ("steps-poor", "1.3.2", False, _doc("How to apply", _page("How to apply", steps))),
        ("signs-poor", "1.3.2", False, _doc("Resolution of thanks", _page("Resolution of thanks", "<p>Adopted.</p>" + signs))),
        ("boxes-good", "1.3.2", True, _doc("Resolution of thanks", _page("Resolution of thanks", "<p>Adopted.</p>" + boxes))),
        ("shape-poor", "1.3.3", False, _doc("Paying a bill", _page(
            "Paying a bill", "<p>To pay, use the address in the round box on the right.</p>"))),
        ("shape-good", "1.3.3", True, _doc("Paying a bill", _page("Paying a bill", "<p>To pay, use the address below, under Where to pay.</p>"
                                           "<h2>Where to pay</h2><p>City Hall, 1 Town Sq.</p>"))),
        ("color-poor", "1.4.1", False, _doc("Your bills", _page("Your bills", _overdue("")))),
        ("color-good", "1.4.1", True, _doc("Your bills", _page("Your bills", _overdue(" overdue")))),
        ("zoom-poor", "1.4.4", False, _doc("Dog licenses", _page(
            "Dog licenses", "<div style='height:20pt;overflow:hidden;width:240pt'><p>Every dog over six months old needs a license. "
                            "Bring proof of a rabies shot and twelve dollars to City Hall before March.</p></div>"))),
        ("zoom-good", "1.4.4", True, _doc("Dog licenses", _page("Dog licenses", "<p>Every dog over six months old needs a license.</p>"))),
        ("picture-words-poor", "1.4.5", False, _doc("Visiting City Hall", _page("Visiting City Hall", picture.format(
            _words_picture(), "City Hall hours: Monday to Friday, 8:00 to 4:30. Closed on all holidays. Bring two forms of identification.")))),
        ("picture-words-good", "1.4.5", True, _doc("Visiting City Hall", _page(
            "Visiting City Hall", "<p>City Hall is open Monday to Friday, 8:00 to 4:30.</p>"))),
        ("bars-poor", "1.4.11", False, _doc("Spending", _page("Spending", _bars("#e8edf3")))),
        ("bars-good", "1.4.11", True, _doc("Spending", _page("Spending", _bars("#1e3a8a")))),
        ("title-poor", "2.4.2", False, _doc("Document 2", _page("Dog license application", "<p>Fill in one for each dog.</p>"))),
        ("title-good", "2.4.2", True, _doc("Dog license application", _page("Dog license application", "<p>Fill in one for each dog.</p>"))),
        ("link-poor", "2.4.4", False, _doc("Dog licenses", _page(
            "Dog licenses", "<p>We have something for dog owners. <a href='https://example.gov/x9'>This one</a>.</p>"))),
        ("link-good", "2.4.4", True, _doc("Dog licenses", _page(
            "Dog licenses", "<p>Bring the <a href='https://example.gov/dog-form'>dog license form</a> to City Hall.</p>"))),
        ("section-poor", "2.4.6", False, _doc("Pet licenses", _page("Pet licenses", _fees("Section 3")))),
        ("section-good", "2.4.6", True, _doc("Pet licenses", _page("Pet licenses", _fees("What a license costs")))),
        ("targets-poor", "2.5.8", False, _doc("Meeting minutes", _page("Meeting minutes", _list_links(5, 1)))),
        ("targets-good", "2.5.8", True, _doc("Meeting minutes", _page("Meeting minutes", _list_links(16, 30)))),
        ("language-poor", "3.1.1", False, _foreign(
            "Recogida de basura", f"<h1>Recogida de basura</h1>{spanish}<p>Para más información, llame al ayuntamiento.</p>")),
        ("language-good", "3.1.1", True, _doc("Trash pickup", _page("Trash pickup", late))),
        ("parts-poor", "3.1.2", False, _doc("Trash pickup", _page("Trash pickup", late + spanish))),
        # WeasyPrint does not write a passage's language into the tags, so the good file has no passage to mark
        ("parts-good", "3.1.2", True, _doc("Trash pickup", _page("Trash pickup", late + "<p>Ask for José at the piñata stand.</p>"))),
    ]
    return made


def write(folder: pathlib.Path) -> None:
    for name, _, _, data in files():
        (folder / f"{name}.pdf").write_bytes(data)
