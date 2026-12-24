# Copyright 2026 Ryan Hankins
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
"""Stored packets are drawn again only when ``PDF_RENDERER_VERSION`` goes up, so a change to how they look must raise it."""

import hashlib

from tests.support.paths import REPO

RECORD = REPO / "tests/rules/pdf_renderer.txt"
APP = REPO / "api/app"


def fingerprint() -> str:
    sources = [*sorted((APP / "modules/agendas/agenda_pdf").glob("*.py")), APP / "pdf/typesetting.py", APP / "pdf/ua.py"]
    digest = hashlib.sha256()
    for source in sources:
        digest.update(source.name.encode() + b"\0" + source.read_bytes() + b"\0")
    return digest.hexdigest()[:16]


def test_a_change_to_the_packet_renderer_raises_its_version():
    from app.modules.agendas.agenda_pdf.packet_and_minutes import PDF_RENDERER_VERSION

    now = f"{PDF_RENDERER_VERSION} {fingerprint()}"
    assert RECORD.read_text().strip() == now, (
        "The code that draws agenda PDFs changed. If its PDFs look or read differently, raise PDF_RENDERER_VERSION "
        f"in packet_and_minutes.py, or finalized packets keep their old copy. Then put the new line in {RECORD.name}; "
        "this test prints it."
    )
