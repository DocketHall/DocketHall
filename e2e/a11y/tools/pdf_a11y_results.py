"""A result for each WCAG criterion and each kind of PDF that DocketHall makes.

Run it through e2e/a11y/tools/generate_a11y_evidence.py. e2e/a11y/PDF_TESTING.md has every step.

A criterion passes only when every way of testing it that e2e/a11y/pdf_criteria.json lists was used and found
nothing. The script checks run here. The answers of the AI judge, from reading each sample and from reading
what VoiceOver said, are kept in e2e/a11y/pdf_answers.json. A sample with no kept answer is not tested, and so
is a criterion that only a person can try.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from fnmatch import fnmatchcase
import io
import json
import pathlib
import sys
import tempfile
from typing import Any

import pdf_wcag_report

ROOT = pathlib.Path(__file__).resolve().parents[3]
CRITERIA = ROOT / "e2e/a11y/criteria.json"
PDF_CRITERIA = ROOT / "e2e/a11y/pdf_criteria.json"
ANSWERS = ROOT / "e2e/a11y/pdf_answers.json"
KEYBOARD_ANSWERS = ROOT / "e2e/a11y/pdf_keyboard_answers.json"
PUBLISHED = ROOT / "api/app/modules/communications/pages/pdf_accessibility_results.json"
STATEMENT = ROOT / "docs/ACCESSIBILITY_STATEMENT.md"
TABLE_START = "<!-- PDF test results: written by e2e/a11y/tools/generate_a11y_evidence.py --pdf-samples ... --publish -->"
TABLE_END = "<!-- end of PDF test results -->"
RESULTS = ("Passed", "Did not pass", "Does not apply", "Not tested")
STILL = {
    "judge": "a review by an AI model", "voiceover": "a test with the VoiceOver screen reader",
    "keyboard": "a test with the keyboard in PDF viewers",
    "person": "a try in a viewer or on a device that the tests do not have",
    "orientation": "a test with a screen held both ways", "reflow": "a test in a narrow window",
    "reflow_judge": "a review of the narrow page by an AI model",
}
ASKED = ("judge", "voiceover", "orientation", "reflow", "reflow_judge", "keyboard")  # the ways whose answers are kept in a file
DONE_BY = {
    "judge": "An AI model read each sample and found no fault.",
    "voiceover": "An AI model read what VoiceOver said for each sample and found no fault.",
    "orientation": "Scripts found no code, opening action, self-arranging form or 'turn your phone' wording in the files, and a "
    "test page built with PDF.js, in a phone-sized Chromium window, showed every page both ways. No real phone was turned.",
    "reflow": "A script made a page 320 px wide from each file's tags. It found no tagged words or pictures missing, no "
    "untagged pictures, no untagged words but page numbers, and nothing but data tables to scroll sideways. This shows the "
    "tags hold what reflow needs, not that any PDF viewer shows it: none was tried.",
    "reflow_judge": "An AI model compared that narrow page with the PDF's pages and found nothing lost that a reader needs.",
    "keyboard": "A script pressed Tab, Shift+Tab, Enter and the scrolling keys in Chromium's PDF viewer and in Firefox, "
    "and watched the screen. On a Mac, Preview and Safari did not move the keyboard to any link in the two of these "
    "files tried, or in one DocketHall did not make.",
}
# What each script check shows when it finds nothing
FOUND_NOTHING = {
    "contrast": "A script measured the contrast of the text. Words inside pictures were not measured.",
    "descriptions": "A script found that each picture a screen reader announces has a description.",
    "tables": "A script found that the tables have marked headings.",
    "headings": "A script found no skipped heading level.",
    "order": "A script compared the order a screen reader follows with the order on the page, and found no step backward.",
    "title": "A script found a title on each file.",
    "links": 'A script found no link that reads as a web address alone or as an unclear word, such as "here".',
    "language": "A script found that each file says which language it is in.",
    "targets": "A script found each small link far enough from the others to press.",
}


def load_criteria() -> tuple[list[dict[str, str]], list[dict[str, Any]]]:
    """The kinds of PDF, and every criterion with how it is tested for them."""
    rules = json.loads(PDF_CRITERIA.read_text(encoding="utf-8"))
    web = {c["id"]: c for c in json.loads(CRITERIA.read_text(encoding="utf-8"))}
    untold = sorted(set(web) - set(rules["criteria"]))
    if untold:
        raise ValueError(f"{PDF_CRITERIA.name} says nothing about {', '.join(untold)}")
    criteria = [
        {"id": number, "title": rule.get("title") or web[number]["title"], "level": rule.get("level") or web[number]["level"],
         "new_in_2_2": web.get(number, {}).get("newIn") == "2.2", **{k: v for k, v in rule.items() if k not in ("title", "level")}}
        for number, rule in rules["criteria"].items()
    ]
    return rules["kinds"], sorted(criteria, key=lambda c: [int(part) for part in c["id"].split(".")])


def kind_of(name: str, kinds: list[dict[str, Any]]) -> str:
    found = [k["id"] for k in kinds if any(fnmatchcase(name, pattern) for pattern in k["samples"])]
    if len(found) != 1:
        raise ValueError(f"The sample {name} belongs to {len(found)} kinds in {PDF_CRITERIA.name}, and must belong to one")
    return found[0]


def script_checks() -> dict[str, Callable[[bytes], list[str]]]:
    """Each check by the name pdf_criteria.json uses. The checks are the ones CI runs on the samples."""
    for folder in (ROOT, ROOT / "e2e/a11y/tools", ROOT / "api"):
        if str(folder) not in sys.path:
            sys.path.append(str(folder))
    from app.pdf import check as _load_first  # noqa: F401
    from app.pdf.check_report import is_placeholder_title
    from pypdf import PdfReader
    from tests.support import pdf_structure as structure
    from validate_pdf_ua_tree import validate_pdf

    def tree(data: bytes) -> dict[str, Any]:
        with tempfile.NamedTemporaryFile(suffix=".pdf") as file:
            file.write(data)
            file.flush()
            return validate_pdf(pathlib.Path(file.name), use_verapdf=False)

    def said(wrong: object, what: str) -> list[str]:
        return [what] if wrong else []

    def of_title(data: bytes) -> list[str]:
        title = tree(data)["title"]
        return said(not title or is_placeholder_title(title), "no true title")

    return {
        "contrast": structure.contrast_problems,
        "links": structure.link_problems,
        "order": lambda data: structure.order_problems(PdfReader(io.BytesIO(data))),
        "fields": lambda data: structure.field_problems(PdfReader(io.BytesIO(data))),
        "tables": lambda data: structure.header_problems(PdfReader(io.BytesIO(data)))
        + said(tree(data)["structure"]["tables_without_th"], "a table has no header cells"),
        "headings": lambda data: tree(data)["skipped_headings"],
        "descriptions": lambda data: said(tree(data)["structure"]["figures_without_alt"], "a picture has no description"),
        "title": of_title,
        "targets": structure.target_problems,
        "language": lambda data: said(not tree(data)["lang"], "no language is set"),
    }


def planted_faults() -> dict[str, bytes]:
    """A small PDF with one fault for each check. A check that misses its fault proves nothing."""
    import pymupdf
    from app.pdf.ua import render_pdf_ua
    from weasyprint import HTML

    def printed(body: str) -> bytes:
        return render_pdf_ua("Sample", body)

    def bare(head: str, body: str, lang: str = ' lang="en"') -> bytes:
        return HTML(string=f"<html{lang}><head>{head}</head><body>{body}</body></html>").write_pdf(pdf_variant="pdf/ua-1")

    with pymupdf.open(stream=printed("<p>Name</p>"), filetype="pdf") as pdf:
        field = pymupdf.Widget()
        field.field_type, field.field_name, field.rect = pymupdf.PDF_WIDGET_TYPE_TEXT, "name", pymupdf.Rect(50, 50, 200, 70)
        pdf[0].add_widget(field)
        with_field = pdf.tobytes()
    dot = "data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHdpZHRoPSI5IiBoZWlnaHQ9IjkiLz4="
    return {
        "contrast": printed('<p style="color:#999999">Pale words</p>'),
        "links": printed('<p><a href="https://example.gov/fees">here</a></p>'),
        "order": printed('<p style="position:relative;top:40pt">Lower on the page</p><p>Higher on the page</p>'),
        "fields": with_field,
        "tables": bare("<title>Sample</title>", "<table><tr><th>Fee</th><td>1</td></tr></table>"),
        "headings": printed("<h1>One</h1><h3>Three</h3>"),
        "descriptions": printed(f'<img src="{dot}" alt="image"/>'),
        "title": bare("<title>untitled</title>", "<p>Words</p>"),
        "targets": printed('<p style="font-size:5pt"><a href="https://example.gov/a">2024</a> <a href="https://example.gov/b">2025</a></p>'),
        "language": bare("<title>Sample</title>", "<p>Words</p>", lang=""),
    }


def check_samples(folder: pathlib.Path, kinds: list[dict[str, Any]]) -> dict[str, dict[str, list[str]]]:
    """For each kind with a sample, what each check found in its samples."""
    checks = script_checks()
    missed = [name for name, pdf in planted_faults().items() if not checks[name](pdf)]
    if missed:
        raise ValueError(f"These checks did not find the fault planted for them: {', '.join(missed)}")
    found: dict[str, dict[str, list[str]]] = {}
    for path in sorted(folder.glob("*.pdf")):
        kind = found.setdefault(kind_of(path.name, kinds), {name: [] for name in checks})
        data = path.read_bytes()
        for name, check in checks.items():
            kind[name] += [f"{path.name}: {problem}" for problem in check(data)]
    return found


def judged_samples(folder: pathlib.Path, kinds: list[dict[str, Any]], answers: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """For each kind, the kept answers about each of its samples. A sample that changed since it was judged has none."""
    import pdf_judge_materials as materials

    judged: dict[str, list[dict[str, Any]]] = {}
    for path in sorted(folder.glob("*.pdf")):
        judged.setdefault(kind_of(path.name, kinds), []).append(answers.get(materials.fingerprint(path), {}))
    return judged


def result_for(criterion: dict[str, Any], found: dict[str, list[str]] | None, judged: list[dict[str, Any]] | None = None) -> str:
    """One criterion for one kind.

    ``found`` is what the checks found in its samples, or None if it has none. ``judged`` holds, for each sample,
    the AI judge's answers by way of testing and then by criterion.
    """
    checks = criterion.get("checks", [])
    wrong = [problem for name in checks for problem in (found or {}).get(name, [])]
    if "doesNotApply" in criterion:
        if wrong:
            raise ValueError(f"{criterion['id']} is listed as not applying, but: {wrong[0]}")
        return "Does not apply"
    if wrong or failures(criterion, judged):
        return "Did not pass"
    done = []
    for way in criterion["needs"]:
        if way == "script":
            done.append(bool(checks) and found is not None and all(name in found for name in checks))
        else:
            done.append(way in ASKED and bool(judged) and all(criterion["id"] in sample.get(way, {}) for sample in judged or []))
    return "Passed" if done and all(done) else "Not tested"


def failures(criterion: dict[str, Any], judged: list[dict[str, Any]] | None) -> list[str]:
    """Why the judge failed any sample on this criterion."""
    said = [sample.get(way, {}).get(criterion["id"]) for sample in judged or [] for way in criterion.get("needs", [])]
    return [verdict["why"] for verdict in said if verdict and not verdict["pass"]]


def note_for(criterion: dict[str, Any], results: set[str], whys: list[str]) -> str:
    if "doesNotApply" in criterion:
        return criterion["doesNotApply"]
    scripts = [FOUND_NOTHING[name] for name in criterion.get("checks", [])]
    if results == {"Passed"}:
        return " ".join(scripts + [DONE_BY[way] for way in criterion["needs"] if way in ASKED])
    if whys:
        return criterion.get("failure", " ".join(dict.fromkeys(whys)))
    if "Not tested" in results and "Passed" in results:
        return "Where it is not tested, a sample has changed since it was judged or recorded."
    if results != {"Not tested"}:
        return ""
    missing = [STILL[way] for way in criterion["needs"] if way != "script"]
    return " ".join(scripts + ([f"Still needed: {' and '.join(missing)}."] if missing else []))


def to_publish(
    found: dict[str, dict[str, list[str]]], sha: str, now_iso: str, judged: dict[str, list[dict[str, Any]]], rounds: dict[str, Any],
) -> dict[str, Any]:
    kinds, criteria = load_criteria()
    rows = []
    for c in criteria:
        results = {k["id"]: result_for(c, found.get(k["id"]), judged.get(k["id"])) for k in kinds}
        whys = [why for k in kinds for why in failures(c, judged.get(k["id"]))]
        rows.append({
            **{key: c[key] for key in ("id", "title", "level", "new_in_2_2")},
            "results": results, "note": note_for(c, set(results.values()), whys),
        })
    return {
        "tested_at": now_iso, "version": sha,
        "judge": rounds.get("judge", {}).get("judge", ""), "voiceover": rounds.get("voiceover", {}).get("heard", ""),
        "kinds": [{"id": k["id"], "name": k["name"]} for k in kinds], "criteria": rows,
    }


def overall(row: dict[str, Any]) -> str:
    """One result across every kind: the worst, and "Passed" only when every kind passed."""
    results = set(row["results"].values())
    for name in ("Did not pass", "Not tested", "Passed"):
        if name in results:
            return name
    return "Does not apply"


def how_judged(saved: dict[str, Any]) -> str:
    """When the scripts ran, and who and what judged, in words for the statement."""
    day, version = saved["tested_at"][:10], saved["version"]
    start = f"Results put together on {day} (UTC), on made-up sample data. Scripts checked the PDFs at commit `{version}`."
    if not saved.get("judge"):
        return f"{start} No person has checked these PDFs. These results come from scripts alone, with no screen reader or AI model."
    heard = f", and read a written record of what {saved['voiceover']} said" if saved.get("voiceover") else ""
    return (
        f"{start} An AI model, {saved['judge']}, judged their pages and tags{heard}. The model's answers, and any "
        "recording, may have been made with earlier versions of the software. They count only for samples whose words, "
        "tags and colors have not changed since, and a change in layout alone may not be noticed. No person has checked "
        "these PDFs or the model's answers."
    )


def published_table(saved: dict[str, Any]) -> str:
    rows = saved["criteria"]
    counts = {
        name: Counter(overall(r) for r in group)
        for name, group in (("2.1", [r for r in rows if not r["new_in_2_2"]]), ("2.2 additions", [r for r in rows if r["new_in_2_2"]]))
    }
    names = {k["id"]: k["name"] for k in saved["kinds"]}
    lines = [
        how_judged(saved),
        "",
        f"Kinds of PDF ({len(names)}): {'; '.join(names.values())}.",
        "",
        "| Level A and AA criteria | " + " | ".join(RESULTS) + " | Total |",
        "|---|" + "---|" * (len(RESULTS) + 1),
        *(f"| WCAG {name} | {' | '.join(str(c[kind]) for kind in RESULTS)} | {sum(c.values())} |" for name, c in counts.items()),
        "",
        "| Criterion | Level | Result | Notes |",
        "|---|---|---|---|",
    ]
    for r in rows:
        each = Counter(r["results"].values())
        result = overall(r) if len(each) == 1 else "; ".join(
            f"{name} for {', '.join(names[k] for k, v in r['results'].items() if v == name)}" for name in each)
        new = " (new in 2.2)" if r["new_in_2_2"] else ""
        lines.append(f"| {r['id']} {r['title']}{new} | {r['level']} | {result} | {r['note']} |")
    return "\n".join(lines)


def run(samples: pathlib.Path, out: pathlib.Path, sha: str, now_iso: str, publish: bool) -> None:
    kinds, criteria = load_criteria()
    kept = json.loads(ANSWERS.read_text(encoding="utf-8")) if ANSWERS.exists() else {"answers": {}, "rounds": {}}
    if KEYBOARD_ANSWERS.exists():
        keys = json.loads(KEYBOARD_ANSWERS.read_text(encoding="utf-8"))
        for mark, row in keys["answers"].items():
            kept["answers"].setdefault(mark, {"sample": row["sample"]}).update(row)
        kept["rounds"].update(keys["rounds"])
    found = check_samples(samples, kinds)
    saved = to_publish(found, sha, now_iso, judged_samples(samples, kinds, kept["answers"]), kept["rounds"])
    out.mkdir(parents=True, exist_ok=True)
    text = pdf_wcag_report.build(saved, criteria, kept["rounds"], len(list(samples.glob("*.pdf"))), STATEMENT.read_text(encoding="utf-8"))
    (out / "PDF_WCAG_RESULTS.md").write_text(text, encoding="utf-8")
    print(f"Wrote {out / 'PDF_WCAG_RESULTS.md'}")
    if publish:
        PUBLISHED.write_text(json.dumps(saved, indent=1) + "\n", encoding="utf-8")
        before, rest = STATEMENT.read_text(encoding="utf-8").split(TABLE_START)
        _, after = rest.split(TABLE_END)
        STATEMENT.write_text(f"{before}{TABLE_START}\n{published_table(saved)}\n{TABLE_END}{after}", encoding="utf-8")
        print(f"Wrote {PUBLISHED}\nWrote {STATEMENT}")
