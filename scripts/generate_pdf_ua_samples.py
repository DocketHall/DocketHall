#!/usr/bin/env python3
"""Generate representative PDF/UA-1 samples for veraPDF validation.

Usage:
    python scripts/generate_pdf_ua_samples.py /tmp/pdf_ua_samples
"""
from __future__ import annotations

import pathlib
import sys
import tempfile

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "api"))

from app.pdf_ua import data_table_html, kv_table_html, render_pdf_ua  # noqa: E402


def generate_samples(out_dir: pathlib.Path) -> list[pathlib.Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    samples: list[tuple[str, str, str]] = [
        (
            "agenda_packet.pdf",
            "City Council Regular Meeting — Packet",
            (
                "<h1>City Council Regular Meeting</h1>"
                + kv_table_html([("Meeting Date", "December 20, 2026"), ("Location", "City Hall Chambers")])
                + "<h2>1. New Business</h2>"
                + "<h3>1.1 Budget Amendment</h3>"
                + "<p>Consideration of FY2027 street maintenance allocation.</p>"
                + "<h4>Spreadsheet Summary</h4>"
                + data_table_html(["Line Item", "Current", "Proposed"], [["Streets", "$120,000", "$145,000"]])
            ),
        ),
        (
            "agenda_minutes.pdf",
            "City Council Regular Meeting — Minutes",
            (
                "<h1>Approved Meeting Minutes</h1>"
                + kv_table_html([("Meeting Date", "December 20, 2026"), ("Status", "Approved")])
                + "<h2>Roll Call</h2>"
                + "<p>Present: Mayor Smith, Council Members Adams, Brooks, and Diaz.</p>"
                + "<h2>Recorded Votes</h2>"
                + data_table_html(["Motion", "Ayes", "Nays", "Result"], [["Approve Consent Agenda", "4", "0", "Passed"]])
            ),
        ),
        (
            "code_book.pdf",
            "Municipal Code Book — Sample",
            (
                "<h1>Code of Ordinances</h1>"
                + "<p class=\"meta\">Sample generated municipal code book.</p>"
                + "<h2>Table of Contents</h2>"
                + "<ul><li>Chapter 1 — General Provisions</li></ul>"
                + "<h2>Chapter 1 — General Provisions</h2>"
                + "<h3>Section 1.01 — Title and Citation</h3>"
                + "<p>This compilation shall be known as the Municipal Code.</p>"
            ),
        ),
        (
            "permit_certificate.pdf",
            "Building Permit Certificate — Sample",
            (
                "<h1>Building Permit Certificate</h1>"
                + kv_table_html([("Permit #", "BP-2026-0042"), ("Address", "100 Main St"), ("Status", "Issued")])
                + "<figure><img alt=\"Verification code placeholder for permit BP-2026-0042\" "
                + "width=\"80\" height=\"80\" "
                + "src=\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='80' height='80' viewBox='0 0 80 80'%3E%3Crect x='4' y='4' width='72' height='72' fill='none' stroke='%230f172a' stroke-width='4'/%3E%3C/svg%3E\" />"
                + "<figcaption>Verification QR code for permit BP-2026-0042.</figcaption></figure>"
            ),
        ),
        (
            "utility_statement.pdf",
            "Utility Billing Statement — Sample",
            (
                "<h1>Monthly Utility Statement</h1>"
                + kv_table_html([("Account #", "UTIL-1001"), ("Service Period", "Nov 2026"), ("Amount Due", "$84.50")])
                + "<h2>Charges</h2>"
                + data_table_html(["Service", "Usage", "Amount"], [["Water", "3,200 gal", "$52.00"], ["Sewer", "3,200 gal", "$32.50"]])
            ),
        ),
    ]

    written: list[pathlib.Path] = []
    for filename, title, body in samples:
        target = out_dir / filename
        target.write_bytes(render_pdf_ua(title, body))
        written.append(target)
    return written


if __name__ == "__main__":
    dest = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(tempfile.gettempdir()) / "pdf_ua_samples"
    files = generate_samples(dest)
    for f in files:
        print(f"generated {f} ({f.stat().st_size} bytes)")
