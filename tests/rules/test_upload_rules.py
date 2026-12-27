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

"""Every upload has a named kind in storage/file_types.py, which says what files it takes, and the browser offers the same ones."""

import ast
import re

import security_guard

from app.storage import file_types
from tests.support.paths import REPO

APP = REPO / "api" / "app"
WEB = REPO / "web" / "src"
KINDS = {name: kind for name, kind in vars(file_types).items() if isinstance(kind, file_types.UploadKind)}

# The kind of file that each route takes. For the others, reading the file is the check.
ROUTES = {
    "ask_to_verify": "ADDRESS_PROOF",
    "upload_backlog_document": "AGENDA_FILE", "upload_council_submission_document": "AGENDA_FILE", "upload_document": "AGENDA_FILE",
    "upload_branding_hero": "CITY_PICTURE", "upload_branding_logo": "CITY_PICTURE",
    "upload_complaint_document": "COMPLAINT_FILE",
    "upload_contractor_coi": "CONTRACTOR_INSURANCE", "upload_contractor_document": "CONTRACTOR_INSURANCE",
    "upload_my_contractor_coi": "CONTRACTOR_INSURANCE",
    "upload_notice_attachment": "NOTICE_FILE",
    "upload_existing_agenda_packet_pdf": "PDF_FILE", "upload_existing_minutes_pdf": "PDF_FILE", "upload_section_pdf": "PDF_FILE",
    "upload_historical_survey": "PERMIT_DOCUMENT", "upload_permit_document": "PERMIT_DOCUMENT",
    "upload_foia_fulfillment_file": "RECORD_FILE", "upload_record_file": "RECORD_FILE",
    "save_order_details": "SPOT_APPLICATION",
    "upload_category_image": "WEB_PICTURE", "upload_photo": "WEB_PICTURE", "upload_post_image": "WEB_PICTURE",
    "upload_section_image": "WEB_PICTURE",
    "add_public_311_photo": "WORK_ORDER_PHOTO",
    "import_archive": "a backup, opened", "upload_media_captions": "captions, read", "import_code_pdfs": "PDFs and ZIPs, each reported",
    "import_bills_csv": "rows, each reported", "import_contractors_csv": "rows, each reported", "import_parcels_csv": "rows, each reported",
    "import_historical_permits_csv": "rows, each reported", "import_utility_csv": "rows, each reported",
    "check_uploaded_pdf": "a PDF tool, keeps nothing", "convert_uploaded_pdf_to_html": "a PDF tool, keeps nothing",
    "remediate_uploaded_pdf": "a PDF tool, keeps nothing", "validate_uploaded_pdf_verapdf": "a PDF tool, keeps nothing",
}

# What the browser offers, and for which kind. The rest are files that the server reads without a kind.
OFFERED = {
    "addressProof": "ADDRESS_PROOF", "agendaFile": "AGENDA_FILE", "cityPicture": "CITY_PICTURE", "complaintFile": "COMPLAINT_FILE",
    "complaintEvidence": "COMPLAINT_FILE", "contractorInsurance": "CONTRACTOR_INSURANCE", "noticeFile": "NOTICE_FILE", "pdf": "PDF_FILE",
    "permitDocument": "PERMIT_DOCUMENT", "recordFile": "RECORD_FILE", "spotApplication": "SPOT_APPLICATION", "webPicture": "WEB_PICTURE",
    "workOrderPhoto": "WORK_ORDER_PHOTO",
}
READ_WITHOUT_A_KIND = {"backup", "captions", "codeImport", "csv", "fieldPhoto", "map"}
# Taken by the server only to say what to send instead (document_privacy.py).
NOT_OFFERED = {"complaintEvidence": {".doc", ".xls", ".heic"}, "workOrderPhoto": {".heic"}}


def _python():
    return {str(p.relative_to(APP)): p.read_text(encoding="utf-8") for p in sorted(APP.rglob("*.py"))}


def _file_routes():
    for text in _python().values():
        for function in security_guard.functions(ast.parse(text)):
            is_route = any(re.match(r"\w*router\.", ast.unparse(d)) for d in function.decorator_list)
            if is_route and any(a.annotation and "UploadFile" in ast.unparse(a.annotation) for a, _ in security_guard.parameters(function)):
                yield function.name


def test_every_route_that_takes_a_file_says_what_kind():
    assert sorted(_file_routes()) == sorted(ROUTES), "Check the file by a kind of storage/file_types.py, then list the route here."
    assert {kind for kind in ROUTES.values() if kind.isupper()} == set(KINDS)


def test_only_these_look_at_the_first_bytes_of_a_file():
    looks = re.compile(r"""startswith\(\(?b["'](?:%PDF|PK|\\x89PNG|\\xff\\xd8|GIF8)|\bdetect_safe_image_type\(""")
    assert {name for name, text in _python().items() if looks.search(text)} == {
        "storage/file_types.py", "images.py",
        # Reading what is stored, made or downloaded, or a file that nothing keeps.
        "modules/codification/import_reading.py", "modules/codification/url_discovery.py", "modules/communications/blog/public.py",
        "modules/gallery/public_routes.py", "pdf/check.py", "pdf/typesetting.py", "pdf_accessibility/remediate.py",
        "document_privacy_worker.py",
    }, "Use validate_document_upload or clean_picture."


def test_the_browser_offers_the_files_that_the_server_takes():
    text = (WEB / "core" / "uploadTypes.ts").read_text(encoding="utf-8")
    offered = {name: set(exts.split(",")) for name, exts in re.findall(r"^  (\w+): '([^']+)',$", text, re.M)}
    assert set(offered) == set(OFFERED) | READ_WITHOUT_A_KIND
    for name, kind in OFFERED.items():
        assert offered[name] == set(KINDS[kind].exts) - NOT_OFFERED.get(name, set()), name


def test_every_file_picker_offers_a_named_kind():
    for page in WEB.rglob("*.tsx"):
        text = page.read_text(encoding="utf-8")
        assert len(re.findall(r'type="file"', text)) == len(re.findall(r"accept=\{UPLOAD_TYPES\.\w+\}", text)), page
        assert not re.search(r"""accept=["']""", text), page


def test_a_refusal_names_the_files_that_are_taken():
    assert file_types.PDF_FILE.refusal == "Send a PDF file"
    assert file_types.CONTRACTOR_INSURANCE.refusal == "Send a PDF, PNG or JPG file"


def test_whoever_runs_the_accessibility_checks_logs_an_override_when_the_file_is_saved():
    """The check runs before the file is saved, and a later question may still keep the file out."""
    checks = {name for name, text in _python().items() if re.search(r"pdf_companions\.enforce_(?:pdf|document)_upload_policy\b", text)}
    logs = {name for name, text in _python().items() if "pdf_companions.record_override(" in text}
    assert checks and checks == logs, "Call pdf_companions.record_override() in the transaction that saves the file."
