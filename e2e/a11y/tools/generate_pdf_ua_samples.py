#!/usr/bin/env python3
"""Generate PDF/UA-1 samples with the application's own PDF builders, for structure and veraPDF checks.

Needs the API requirements installed (no database). Usage:
    python e2e/a11y/tools/generate_pdf_ua_samples.py /tmp/pdf_ua_samples
"""
from __future__ import annotations

import os
import pathlib
import sys
import tempfile
from datetime import date

REPO_ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "api"))
sys.path.insert(0, str(REPO_ROOT / "e2e/a11y/tools"))

# The application loads pdf_check before the PDF modules that import it.
from app.pdf import check as pdf_check  # noqa: E402,F401
from app.modules.agendas.agenda_pdf import build_agenda_packet_pdf, build_minutes_pdf, render_single_document_pdf  # noqa: E402
from app.modules.codification.code_pdfs import build_full_code_pdf  # noqa: E402
from app.modules.utilities.statement_pdfs import render_utility_batch_pdf  # noqa: E402
from app.modules.permits.compliance.certificate import _render_certificate_pdf  # noqa: E402

import pdf_ua_fixtures as fixtures  # noqa: E402

BASE_URL = "https://city.example.gov"


def generate_samples(out_dir: pathlib.Path) -> list[pathlib.Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("APP_BASE_URL", BASE_URL)
    prefs = {"city_name": "Exampleville", "include_item_cover_sheets": True}
    agenda, files = fixtures.sample_agenda()
    chapters, sec_keys, code_files = fixtures.sample_code_chapters()

    samples = {
        "agenda_packet.pdf": build_agenda_packet_pdf(agenda, files.__getitem__, preferences=prefs),
        "agenda_summary.pdf": build_agenda_packet_pdf(agenda, files.__getitem__, preferences=prefs, summary_only=True),
        "agenda_minutes.pdf": build_minutes_pdf(agenda, files.__getitem__, preferences=prefs),
        "code_book.pdf": build_full_code_pdf("Exampleville", chapters, sec_keys, BASE_URL, code_files.get),
        "compliance_certificate.pdf": _render_certificate_pdf(
            fixtures.SAMPLE_COMPLIANCE_PROGRAM,
            '<p class="letterhead"><strong>City of Oakridge</strong><br/>1 Town Sq · 651-555-0100</p>',
            f"{BASE_URL}/api/permits/public/verify?code=sample",
            date(2027, 6, 1),  # between the sample's last inspection and its next
        ),
        "utility_statement.pdf": render_utility_batch_pdf([fixtures.SAMPLE_UTILITY_BILL]),
        "agenda_packet_without_cover_sheets.pdf": build_agenda_packet_pdf(
            agenda, files.__getitem__, preferences={**prefs, "include_item_cover_sheets": False}
        ),
        "agenda_minutes_draft.pdf": build_minutes_pdf(
            {**agenda, "minutes_status": "draft"}, files.__getitem__, preferences=prefs, watermark_draft=True
        ),
    }
    item = agenda["items"][0]
    for doc in item["documents"]:
        if doc["doc_type"] != "PDF":
            samples[f"attachment_{doc['doc_type'].lower()}.pdf"] = render_single_document_pdf(
                item, doc, files[doc["object_key"]]
            )
    photo = {**item["documents"][-1], "title": "Trail photo", "filename": "trail.jpg", "doc_type": "JPG"}
    samples["attachment_jpg.pdf"] = render_single_document_pdf(item, photo, fixtures.jpg_bytes())

    # A logo, and items marked as changed after the agenda went out
    changed = {**agenda, "items": [
        {**item, "id": n, "position": n, "title": title, "revision_status": status, "documents": []}
        for n, title, status in ((1, "Variance request", "revised"), (2, "Snow removal contract", "addendum"))
    ]}
    samples["agenda_packet_revised_with_logo.pdf"] = build_agenda_packet_pdf(
        changed, {**files, "logo.png": fixtures.png_bytes()}.__getitem__, preferences={**prefs, "city_logo_key": "logo.png"}
    )
    # Resolutions, ordinances and web versions that the packet shows in place of their PDFs
    inline_agenda, inline_files = fixtures.agenda_with_inline_documents()
    samples["agenda_packet_with_inline_documents.pdf"] = build_agenda_packet_pdf(
        inline_agenda, inline_files.__getitem__, preferences=prefs
    )
    for name, filename, data in (
        ("attachment_pptx_chart.pdf", "water.pptx", fixtures.pptx_chart_bytes()),
        ("attachment_docx_not_shown.pdf", "water.docx", fixtures.docx_chart_bytes()),
    ):
        doc = {**photo, "title": "Water report", "filename": filename, "doc_type": filename.rsplit(".", 1)[1].upper()}
        samples[name] = render_single_document_pdf(item, doc, data)

    written: list[pathlib.Path] = []
    for filename, data in samples.items():
        target = out_dir / filename
        target.write_bytes(data)
        written.append(target)
    return written


if __name__ == "__main__":
    dest = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(tempfile.gettempdir()) / "pdf_ua_samples"
    for f in generate_samples(dest):
        print(f"generated {f} ({f.stat().st_size} bytes)")
