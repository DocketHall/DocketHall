"""Put what VoiceOver said before the AI judge, with recordings that have a fault put into them.

VoiceOver cannot be made to misread on demand, so each planted fault is a copy of a real recording with something
taken out or moved: what a listener would hear if the file were at fault. A batch never holds both a recording
and its altered copy. Used by e2e/a11y/tools/pdf_judge.py.
"""
from __future__ import annotations

from collections.abc import Callable
import hashlib
import io
import json
import pathlib
import re
import shutil
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[3]
WORDS = ROOT / "e2e/voiceover/pdf/heard"
PROMPT = ROOT / "e2e/a11y/pdf_heard_prompt.md"
CRITERIA = ("1.3.1", "1.3.2", "4.1.2")


def preview_only(words: str) -> str:
    return "##### Preview\n" + words.split("##### Preview\n", 1)[1].split("\n##### ", 1)[0]


def without_header_names(words: str, headers: list[str]) -> str:
    """A table cell is said without the name of its column or row."""
    for header in sorted(headers, key=len, reverse=True):
        said = re.escape(header.replace("/", "slash"))
        words = re.sub(rf"(?<![\w#]){said}(?=[^\s,/)])(?! column)", "", words)
    return words


def without_headings(words: str, _headers: list[str]) -> str:
    words = re.sub(r"heading level \d ", "", words)
    return re.sub(r"(\[aright\] |\[rotor\] )Heading menu.*(\n\[adown\].*)*", r"\1Heading menu / No items in Heading menu", words)


def out_of_order(words: str, _headers: list[str]) -> str:
    """The second half of the read-through comes before the first."""
    lines = words.split("\n")
    start = lines.index("--- from the top ---") + 1
    end = next(i for i in range(start, len(lines)) if lines[i].startswith("==="))
    middle = (start + end) // 2
    lines[start:end] = lines[middle:end] + lines[start:middle]
    return "\n".join(lines)


def links_as_text(words: str, _headers: list[str]) -> str:
    words = re.sub(r"(level \d )?\blink,? (?=\S)(?!menu)", "", words)
    return re.sub(r"(\[aright\] |\[rotor\] )Link menu.*(\n\[adown\].*)*", r"\1Link menu / No items in Link menu", words)


def links_without_names(words: str, _headers: list[str]) -> str:
    words = re.sub(r"(?m)(\blink,?) [^/\n]+$", r"\1", words)
    return re.sub(r"Link menu / On item.*(\n\[adown\].*)*", "Link menu / On item 1: link", words)


# (name of the altered copy, criterion, the sample it is made from, what is done to it). Two for each criterion.
PLANTED: tuple[tuple[str, str, str, Callable[[str, list[str]], str]], ...] = (
    ("cells-poor", "1.3.1", "report_doli", without_header_names),
    ("headings-poor", "1.3.1", "violation_notice", without_headings),
    ("order-poor", "1.3.2", "hearing_letters", out_of_order),
    ("steps-poor", "1.3.2", "certificate_of_occupancy_without_passing", out_of_order),
    ("links-poor", "4.1.2", "code_book", links_as_text),
    ("names-poor", "4.1.2", "agenda_packet", links_without_names),
)


def _headers(pdf: pathlib.Path) -> list[str]:
    import pdf_judge_materials as materials

    lines = materials.describe(pdf).split("\n")
    found = []
    for number, line in enumerate(lines):
        if line.strip().startswith("TH ") and number + 1 < len(lines):
            said = re.search(r"'(.*?)'?$", lines[number + 1])
            if said:
                found.append(said[1].strip())
    return [header for header in found if header]


def _write(folder: pathlib.Path, name: str, pdf: pathlib.Path, words: str) -> None:
    import pymupdf

    import pdf_judge_materials as materials

    (folder / f"{name}.txt").write_text(materials.describe(pdf), encoding="utf-8")
    (folder / f"{name}.heard.txt").write_text(words, encoding="utf-8")
    with pymupdf.open(stream=io.BytesIO(pdf.read_bytes()), filetype="pdf") as document:
        for number, page in enumerate(document, 1):
            page.get_pixmap(dpi=96).save(folder / f"{name}-p{number}.png")


def bundle(samples: pathlib.Path, out: pathlib.Path, seed: int) -> None:
    """Three batches. Each holds a third of the samples and at least one planted fault for each criterion."""
    import pdf_judge_materials as materials

    names = sorted(path.stem for path in WORDS.glob("*.txt"))
    if not names:
        raise SystemExit(f"No recorded words in {WORDS}")
    sources = [source for _, _, source, _ in PLANTED]
    # Of each pair, the first is read as it is in batch 1 and the second in batch 2.
    home = {source: number % 2 for number, source in enumerate(sources)}
    rest = [name for name in names if name not in sources]
    home |= {name: (number + 2) % 3 for number, name in enumerate(rest)}
    prompt = PROMPT.read_text(encoding="utf-8").split("\n---\n", 1)[1].lstrip()
    key: dict[str, Any] = {}
    for batch in range(3):
        folder = out / f"batch{batch + 1}"
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True)
        (folder / "instructions.md").write_text(prompt, encoding="utf-8")
        work: list[tuple[str, tuple[str, str] | None]] = [(name, None) for name in names if home[name] == batch]
        work += [(source, (planted, criterion)) for planted, criterion, source, _ in PLANTED if home[source] != batch]
        work.sort(key=lambda item: hashlib.sha256(f"{seed} {batch} {item[0]} {item[1]}".encode()).digest())
        for position, (source, planted) in enumerate(work, 1):
            name = f"doc{position:02d}"
            pdf = samples / f"{source}.pdf"
            words = (WORDS / f"{source}.txt").read_text(encoding="utf-8")
            if planted:
                change = next(change for label, _, _, change in PLANTED if label == planted[0])
                before = preview_only(words)
                words = change(before, _headers(pdf))
                if words == before:
                    raise ValueError(f"The fault {planted[0]} changed nothing in the words for {source}")
                key[f"batch{batch + 1}/{name}"] = {"planted": planted[1], "good": False, "file": planted[0]}
            else:
                key[f"batch{batch + 1}/{name}"] = {"sample": f"{source}.pdf", "fingerprint": materials.fingerprint(pdf)}
            _write(folder, name, pdf, words)
    (out / "key.json").write_text(json.dumps(key, indent=1) + "\n", encoding="utf-8")
    print(f"Wrote 3 batch folders and key.json to {out}")
