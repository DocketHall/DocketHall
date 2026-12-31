"""What the AI judge is shown of one PDF for the Matterhorn Protocol, and the fingerprint that ties its answers to that.

More than e2e/a11y/tools/pdf_judge_materials.py shows for WCAG: the attributes of each tag, the header cells that each table
cell names, and all that is drawn outside the tags.
"""
from __future__ import annotations

from collections import Counter
import hashlib
import pathlib

from matterhorn_file import File, Tag
from pdf_judge_materials import CSS_PX, _colors, _outline, steady
import pymupdf

SHOWN = ("/Scope", "/ColSpan", "/RowSpan", "/ListNumbering", "/Role", "/Desc")


def _about(tag: Tag, heads: dict[str, str]) -> str:
    said = [f'{name[1:].lower()}="{tag.element[name]}"' for name in ("/Alt", "/ActualText", "/Lang") if name in tag.element]
    attributes = tag.attributes()
    said += [f"{name[1:]}={str(attributes[name]).lstrip('/')}" for name in SHOWN if name in attributes]
    if attributes.get("/Headers"):
        said.append(f"headers=[{'; '.join(heads.get(str(one), 'NOT FOUND') for one in attributes['/Headers'])}]")
    if any(isinstance(kid, dict) and kid.get("/Type") == "/OBJR" for kid in _kids(tag)):
        said.append("(can be pressed)")
    return " ".join(said)


def _kids(tag: Tag) -> list:
    kids = tag.element.get("/K")
    kids = [] if kids is None else kids.get_object()
    return [one.get_object() for one in (kids if isinstance(kids, list) else [kids])]


def tree(file: File) -> list[str]:
    heads = {str(tag.element["/ID"]): file.said(tag) for tag in file.role("TH") if "/ID" in tag.element}
    pictures = {(one.page, one.mcid) for one in file.drawn if one.kind == "image" and one.mcid is not None}
    lines = []
    for tag in file.tags:
        words = "".join(file.words.get(mark, "") for mark in tag.marks)
        page = f"[p{tag.marks[0][0] + 1}]" if tag.marks else ""
        lines.append("  " * len(tag.above) + " ".join(filter(None, (tag.role, _about(tag, heads), page, repr(words) if words else "",
                                                                "(a picture)" if pictures & set(tag.marks) else ""))))
    return lines


def outside(file: File) -> list[str]:
    """What is drawn outside the tags, as artifacts: the words one by one, and how many shapes and pictures."""
    lines, shapes = [], Counter()
    for one in file.artifacts():
        said = one.artifact or {}
        kind = " ".join(str(said[name])[1:] for name in ("/Type", "/Subtype") if name in said) or "of no stated kind"
        wide, high = one.box[2] - one.box[0], one.box[3] - one.box[1]
        if one.kind == "text":
            if one.words.strip():
                lines.append(f"page {one.page + 1}: the words {one.words.strip()!r}, an artifact ({kind})")
        else:
            what = "pictures" if one.kind == "image" else "thin lines" if min(wide, high) <= 2 else "boxes or shapes"
            shapes[(one.page + 1, what)] += 1
    return lines + [f"page {page}: {count} {what}, artifacts" for (page, what), count in sorted(shapes.items())]


def describe(path: pathlib.Path) -> str:
    file = File(path.read_bytes())
    links, pictures = [], []
    with pymupdf.open(path) as pdf:
        for page in pdf:
            for link in page.get_links():
                target = link.get("uri") or f"page {link.get('page', 0) + 1} of this file"
                links.append(f"page {page.number + 1}: {' '.join(page.get_textbox(link['from'] + (1, 1, -1, -1)).split())!r} goes to {target}")
            pictures += [
                f"page {page.number + 1}: {i['width']} x {i['height']} pixels, shown {(i['bbox'][2] - i['bbox'][0]) * CSS_PX:.0f} CSS px wide"
                for i in page.get_image_info()
            ]
        head = [f"Title: {pdf.metadata.get('title')!r}", f"Language: {file.root.get('/Lang')}", f"Pages: {pdf.page_count}"]
        colors = _colors(pdf)
    return "\n".join([
        *head, "", "BOOKMARKS", *(_outline(file.reader, file.reader.outline) or ["none"]), "", "TAGS IN READING ORDER", *tree(file), "",
        "DRAWN OUTSIDE THE TAGS", *(outside(file) or ["nothing"]), "", "LINKS", *(links or ["none"]), "",
        "PICTURES PLACED AS IMAGES", *(pictures or ["none"]), "", "COLORS", *colors,
    ]) + "\n"


def fingerprint(path: pathlib.Path) -> str:
    """The same for two samples of one kind made by the same code: random numbers, line breaks and row order left out."""
    file = File(path.read_bytes())

    def shape(tag: Tag) -> str:
        inside = [shape(kid) for kid in tag.kids]
        words = "".join(file.words.get(mark, "") for mark in tag.marks) + "".join(sorted(inside, key=steady) if tag.role == "TBody" else inside)
        about = " ".join(part for part in (_about(tag, {}).split(" headers=[")[0],) if part)
        return words if tag.role in ("Span", "NonStruct") else f"<{tag.role} {about}>{words}</{tag.role}>"

    with pymupdf.open(path) as pdf:
        head = f"{pdf.metadata.get('title')} {file.root.get('/Lang')}"
        colors = sorted({line.split(" (")[0] for line in _colors(pdf)})
    words = sorted({steady(line.split(": ", 1)[1]) for line in outside(file) if ": the words " in line})
    said = "\n".join([steady(head), steady(shape(file.tags[0])), *colors, *words])
    return hashlib.sha256("".join(said.split()).encode()).hexdigest()[:16]


def draw(path: pathlib.Path, out: pathlib.Path, name: str) -> None:
    with pymupdf.open(path) as pdf:
        for number, page in enumerate(pdf, 1):
            page.get_pixmap(dpi=110).save(out / f"{name}-p{number}.png")
