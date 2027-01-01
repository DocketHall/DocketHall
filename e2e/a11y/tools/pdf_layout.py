"""Orientation (1.3.4) and reflow (1.4.10) of the PDF samples. e2e/a11y/PDF_TESTING.md has every step.

1. planted: small PDFs, each with one fault, for the scripts and for the AI judge. e2e/a11y/pdf_layout/run.mjs
   then tries them, and the samples, in a browser.
2. check: looks in each file for what could hold it to one way round, makes sure every planted fault was found,
   saves what the scripts found and makes the folders for the judges.
3. score: keeps a judge's answers only when it failed every faulty file.

Run it through e2e/a11y/tools/pdf-in-docker.sh, which has the libraries.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import shutil
from typing import Any

import pdf_judge
import pdf_judge_materials as materials
import pymupdf
from app.pdf.ua import render_pdf_ua
from pypdf import PdfReader, PdfWriter
from pypdf.generic import ArrayObject, DictionaryObject, NameObject, NumberObject, TextStringObject

ROOT = pathlib.Path(__file__).resolve().parents[3]
PROMPT = ROOT / "e2e/a11y/pdf_reflow_prompt.md"
# Words that ask the reader to hold the screen one way (WCAG failure technique F100)
_TURN = re.compile(
    r"\b(?:turn|rotate|hold|flip)\b[^.]{0,30}\b(?:phone|tablet|device|screen)\b"
    r"|\b(?:phone|tablet|device|screen)\b[^.]{0,30}\b(?:sideways|landscape|portrait)\b"
    r"|\b(?:view|read)\b[^.]{0,30}\bin (?:landscape|portrait)\b", re.IGNORECASE,
)


def orientation_problems(path: pathlib.Path) -> list[str]:
    """What in a file could hold it to one way round: a script or a form that runs, or words that ask for it."""
    reader = PdfReader(path)
    root = reader.trailer["/Root"]
    found = []
    if "/JavaScript" in root.get("/Names", {}) or "/AA" in root:
        found.append("the file runs a script")
    opened = root.get("/OpenAction")
    if isinstance(opened, DictionaryObject) and opened.get("/S") != "/GoTo":
        found.append("the file does something of its own when opened")
    if "/XFA" in root.get("/AcroForm", {}):
        found.append("the file has a form that lays itself out")
    for page in reader.pages:
        actions = [a.get_object().get("/A", {}) for a in page.get("/Annots", [])]
        if "/AA" in page or any(a.get("/S") == "/JavaScript" for a in actions):
            found.append("a page runs a script")
    with pymupdf.open(path) as pdf:
        words = " ".join(" ".join(page.get_text().split()) for page in pdf)
    found += [f"the words ask for one way round: {hit.group(0)!r}" for hit in _TURN.finditer(words)]
    return found


# ----- planted faults -----

_BLOCK = '<span style="display:inline-block; width:9pt; height:9pt; border:1pt solid #000; background:{}">&#160;</span>'
_BAR = '<div style="width:{}pt; height:10pt; background:#1e3a8a">&#160;</div>'


def script_faults() -> dict[str, tuple[str, str, str]]:
    """By name: the way of testing that must find it, the words its finding holds, and the HTML."""
    wide = "<table>" + "".join("<tr>" + "<td>Appropriation</td>" * 6 + "</tr>" for _ in range(2)) + "</table>"
    return {
        "planted_turn": ("orientation", "one way round", "<h1>Fees</h1><p>Turn your phone sideways to read the table.</p>"),
        "planted_script": ("orientation", "of its own when opened", "<h1>Fees</h1><p>The fee is 10 dollars.</p>"),
        "planted_outside_tags": ("reflow", "Lost when reflowed", "<h1>Notice</h1><p>You may appeal.</p>"),
        "planted_loose_picture": ("reflow", "outside every figure tag", "<h1>Trail</h1><p>Map of the trail.</p>"),
        "planted_wide_layout": ("reflow", "sideways", f"<h1>Accounts</h1>{wide}"),
        "planted_picture_box": ("reflow", "Picture lost", ""),
    }


def judge_exam() -> list[tuple[str, bool, str]]:
    """By name: whether it is good, and the HTML. Only a reader can tell what a narrow page has lost."""
    choose = "<h1>Your choice</h1><p>The city marked the service you have.</p>"
    return [
        ("drawn_boxes", False, f"{choose}<p>{_BLOCK.format('#000')} Weekly pickup</p><p>{_BLOCK.format('#fff')} Monthly pickup</p>"),
        ("drawn_bars", False, "<h1>Water use</h1><p>The length of each bar shows the gallons used, out of 300.</p>"
         f"<p>June</p>{_BAR.format(280)}<p>July</p>{_BAR.format(90)}"),
        ("struck_words", False, "<h1>Amendment</h1><p>Words with a line through them are removed from the code.</p>"
         '<p>Dogs may run <span style="text-decoration:line-through">at large</span> on a leash in parks.</p>'),
        ("worded_choice", True, f"{choose}<p>Weekly pickup: chosen</p><p>Monthly pickup: not chosen</p>"),
        ("plain_letter", True, "<h1>Hearing</h1><p>The council meets on March 1 at 6:30 PM. You may speak for three minutes.</p>"),
    ]


def _under(element: DictionaryObject):
    yield element
    kids = element.get("/K", [])
    for kid in kids if isinstance(kids, ArrayObject) else [kids]:
        if isinstance(kid.get_object(), DictionaryObject):
            yield from _under(kid.get_object())


def planted(out: pathlib.Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for name, (_, _, body) in script_faults().items():
        path = out / f"{name}.pdf"
        extra = "@page { @top-center { content: 'Appeal by January 4' } }" if name == "planted_outside_tags" else ""
        if name == "planted_picture_box":
            from app.pdf.ua import qr_img_html
            body = f"<h1>Permit</h1><p>{qr_img_html('https://example.gov/a', 'QR code to a page')}</p>"
        path.write_bytes(render_pdf_ua("Sample", body, extra_css=extra))
        if name == "planted_loose_picture":
            with pymupdf.open(path) as pdf:
                square = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 40, 40))
                square.set_rect(square.irect, (0, 0, 0))
                pdf[0].insert_image(pymupdf.Rect(100, 300, 180, 380), pixmap=square)
                pdf.saveIncr()
        if name == "planted_script":
            writer = PdfWriter(clone_from=path)
            writer.root_object[NameObject("/OpenAction")] = DictionaryObject({
                NameObject("/S"): NameObject("/JavaScript"), NameObject("/JS"): TextStringObject("this.zoom = 100;")})
            writer.write(path)
        if name == "planted_picture_box":
            writer = PdfWriter(clone_from=path)
            for reference in writer.root_object["/StructTreeRoot"]["/K"][0].get_object()["/K"]:
                element = next((k for k in _under(reference.get_object()) if k.get("/S") == "/Figure"), None)
                if element:
                    element["/A"][NameObject("/BBox")] = ArrayObject([NumberObject(n) for n in (400, 100, 470, 170)])
            writer.write(path)
    for name, _, body in judge_exam():
        (out / f"exam_{name}.pdf").write_bytes(render_pdf_ua("Sample", body))


# ----- check -----


def found_by(way: str, path: pathlib.Path, layout: dict[str, Any]) -> list[str]:
    seen = layout["files"][path.name]
    if way == "orientation":
        return orientation_problems(path) + seen["orientation"]
    return seen["reflow"]["faults"]


def exam_of(made: pathlib.Path, layout: dict[str, Any], way: str, criterion: str) -> list[dict[str, Any]]:
    """Every planted fault for one way of testing must be found by it."""
    faults = {name: words for name, (its_way, words, _) in script_faults().items() if its_way == way}
    missed = [name for name, words in faults.items() if not any(words in said for said in found_by(way, made / f"{name}.pdf", layout))]
    if missed:
        raise SystemExit(f"The {way} test did not find the fault planted in: {', '.join(missed)}")
    return [{"batch": "planted", "criterion": criterion, "faulty": len(faults), "missed": [], "good": 0, "good_refused": [], "counts": True}]


def bundle(samples: pathlib.Path, seen: pathlib.Path, made: pathlib.Path, made_seen: pathlib.Path, out: pathlib.Path, batches: int) -> None:
    """One folder for each judge: the pages of each file and the narrow page built from its tags, under a plain name."""
    real = sorted(samples.glob("*.pdf"))
    exam = [(made / f"exam_{name}.pdf", good) for name, good, _ in judge_exam()]
    prompt = PROMPT.read_text(encoding="utf-8").split("\n---\n", 1)[1].lstrip()
    key: dict[str, Any] = {}
    shutil.rmtree(out, ignore_errors=True)
    for number in range(1, batches + 1):
        folder = out / f"batch{number}"
        folder.mkdir(parents=True)
        (folder / "instructions.md").write_text(prompt, encoding="utf-8")
        batch: list[tuple[pathlib.Path, bool | None]] = [(path, None) for path in real[number - 1::batches]] + exam
        batch.sort(key=lambda item: hashlib.sha256(f"{number} {item[0].name}".encode()).digest())
        for position, (path, good) in enumerate(batch, 1):
            name = f"doc{position:02d}"
            narrow = (seen if good is None else made_seen) / path.stem
            for picture in sorted(narrow.glob("reflow-*.png")):
                shutil.copy(picture, folder / picture.name.replace("reflow", f"{name}-narrow"))
            shutil.copy(narrow / "reflow.txt", folder / f"{name}-narrow.txt")
            with pymupdf.open(path) as pdf:
                for page_number, page in enumerate(pdf, 1):
                    page.get_pixmap(dpi=96).save(folder / f"{name}-page{page_number}.png")
            key[f"batch{number}/{name}"] = (
                {"sample": path.name, "fingerprint": materials.fingerprint(path)} if good is None
                else {"planted": "1.4.10", "good": good, "file": path.stem}
            )
    (out / "key.json").write_text(json.dumps(key, indent=1) + "\n", encoding="utf-8")


def check(work: pathlib.Path, day: str, batches: int) -> None:
    """``work`` holds samples/, planted/, and seen/ and planted-seen/ that run.mjs wrote for them."""
    samples, made = work / "samples", work / "planted"
    layout = json.loads((work / "seen/layout.json").read_text(encoding="utf-8"))
    broken = json.loads((work / "planted-seen/layout.json").read_text(encoding="utf-8"))
    if not (layout["pinned_layout_found"] and broken["pinned_layout_found"]):
        raise SystemExit("The viewer test did not find the layout pinned to one orientation")
    rows: dict[str, dict[str, Any]] = {}
    failed = []
    for way, criterion in (("orientation", "1.3.4"), ("reflow", "1.4.10")):
        exam = exam_of(made, broken, way, criterion)
        kept: dict[str, Any] = {}
        for path in sorted(samples.glob("*.pdf")):
            said = found_by(way, path, layout)
            row = kept.setdefault(materials.fingerprint(path), {"sample": path.name, way: {}})
            if said or criterion not in row[way]:
                row[way][criterion] = {"pass": not said, **({"why": "; ".join(said[:3])} if said else {})}
            failed += [f"{path.name} {criterion}: {s}" for s in said]
        rows[way] = {"answers": kept, "exam": exam}
    for way, found in rows.items():
        pdf_judge.save(found, way, f"scripts and {layout['viewer']}", day)
    bundle(samples, work / "seen", made, work / "planted-seen", work / "bundle", batches)
    print(f"{len(list(samples.glob('*.pdf')))} samples checked, {len(failed)} faults. Judge folders are in {work / 'bundle'}")
    print("\n".join(failed))


def score(work: pathlib.Path, judge: str, day: str) -> None:
    out = work / "bundle"
    key = json.loads((out / "key.json").read_text(encoding="utf-8"))
    answers = {path.parent.name: json.loads(path.read_text(encoding="utf-8")) for path in out.glob("batch*/answers.json")}
    missing = sorted({name.split("/")[0] for name in key} - set(answers))
    if missing:
        raise SystemExit(f"No answers yet from: {', '.join(missing)}")
    found = pdf_judge.score(key, answers, "reflow_judge", ("1.4.10",))
    if not found["answers"]:
        raise SystemExit(f"No answer counts: every judge missed a planted fault. {found['exam']}")
    pdf_judge.save(found, "reflow_judge", judge, day)
    for row in found["exam"]:
        print(f"{row['batch']}: missed {row['missed']}, refused good {row['good_refused']}, counts: {row['counts']}")
    for row in found["answers"].values():
        for criterion, verdict in row["reflow_judge"].items():
            if not verdict["pass"]:
                print(f"  {row['sample']} {criterion}: {verdict['why']}")
    print(f"{len(found['answers'])} samples answered")


def main() -> None:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("planted").add_argument("out", type=pathlib.Path)
    checking = commands.add_parser("check")
    checking.add_argument("work", type=pathlib.Path)
    checking.add_argument("--date", required=True)
    checking.add_argument("--batches", type=int, default=3)
    marking = commands.add_parser("score")
    marking.add_argument("work", type=pathlib.Path)
    marking.add_argument("--judge", required=True)
    marking.add_argument("--date", required=True)
    args = parser.parse_args()
    if args.command == "planted":
        planted(args.out)
    elif args.command == "check":
        check(args.work, args.date, args.batches)
    else:
        score(args.work, args.judge, args.date)


if __name__ == "__main__":
    main()
