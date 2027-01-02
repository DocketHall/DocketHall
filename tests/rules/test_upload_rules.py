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

from app.middleware import body_guard
from app.storage import file_types
from tests.support.paths import REPO
from tests.support.payments import ok
from tests.support.uploads import ROUTES, limit_size

APP = REPO / "api" / "app"
WEB = REPO / "web" / "src"
KINDS = {name: kind for name, kind in vars(file_types).items() if isinstance(kind, file_types.UploadKind)}

# A resident's file on a complaint: the same route, and fewer kinds in the box.
OFFERED_ONLY = {"COMPLAINT_EVIDENCE"}
# Never sent: the browser reads it.
READ_IN_THE_BROWSER = {"SITE_EXPORT"}


def _python():
    return {str(p.relative_to(APP)): p.read_text(encoding="utf-8") for p in sorted(APP.rglob("*.py"))}


def _file_routes():
    for text in _python().values():
        for function in security_guard.functions(ast.parse(text)):
            is_route = any(re.match(r"\w*router\.", ast.unparse(d)) for d in function.decorator_list)
            if is_route and any(a.annotation and "UploadFile" in ast.unparse(a.annotation) for a, _ in security_guard.parameters(function)):
                yield function.name


def test_every_route_that_takes_a_file_says_what_kind():
    assert sorted(_file_routes()) == sorted(ROUTES), "Check the file by a kind of storage/file_types.py, then list the route in tests/support/uploads.py."
    assert set(ROUTES.values()) | OFFERED_ONLY | READ_IN_THE_BROWSER == set(KINDS)


def test_only_these_look_at_the_first_bytes_of_a_file():
    looks = re.compile(r"""startswith\(\(?b["'](?:%PDF|PK|\\x89PNG|\\xff\\xd8|GIF8)|\bdetect_safe_image_type\(""")
    assert {name for name, text in _python().items() if looks.search(text)} == {
        "storage/file_types.py", "storage/images.py",
        # Reading what is stored, made or downloaded, or a file that nothing keeps.
        "modules/codification/import_reading.py", "modules/codification/url_discovery.py", "modules/communications/blog/public.py",
        "modules/gallery/public_routes.py", "pdf/check.py", "pdf/typesetting.py", "pdf_accessibility/remediate.py",
        "storage/document_privacy_worker.py",
    }, "Use validate_document_upload or clean_picture."


def test_an_upload_is_read_by_its_kind():
    """So that the size comes from the list, and a file that is empty or too large gets one answer."""
    reads = re.compile(r"\b(?:file|up|upload)(?:\.file)?\.read\(")
    assert {name for name, text in _python().items() if reads.search(text)} == {
        "storage/reading.py",
        "backup/archive.py",  # written to disk in pieces
        "modules/codification/bulk_import.py",  # many files at once, with a limit for all of them
    }, "Use read_upload or read_upload with a kind of storage/file_types.py."


def test_a_size_limit_for_uploads_is_only_in_the_list():
    limits = {name for name, text in _python().items() if re.search(r"env_settings\.max_(?:repo_file|permit_doc|code_pdf)_bytes", text)}
    assert limits == {"storage/file_types.py"}


def _pages():
    return {str(p.relative_to(WEB)): p.read_text(encoding="utf-8") for p in sorted([*WEB.rglob("*.tsx"), *WEB.rglob("*.ts")]) if "__tests__" not in p.parts}


def test_the_largest_file_fits_in_the_body_of_a_request():
    """The form around the file needs room too. A restore has a limit of its own."""
    kinds = {name: kind.max_bytes for name, kind in vars(file_types).items() if isinstance(kind, file_types.UploadKind)}
    assert kinds.pop("BACKUP_ARCHIVE") < body_guard.BACKUP_IMPORT_BODY_BYTES
    assert max(kinds.values()) < body_guard.UPLOAD_BODY_BYTES


def test_every_file_box_has_a_kind_of_the_server():
    """core/FileInput.tsx then offers the right files, says how large they may be and refuses a larger one."""
    boxes = {name for name, text in _pages().items() if re.search(r"""type(?:=|: )["']file["']""", text)}
    assert boxes == {
        "core/FileInput.tsx",
        "modules/permits/property/MapToolbar.tsx",  # drawn in the browser and never sent
    }, "Use FileInput or FileButton."
    used: set[str] = set()
    for name, text in _pages().items():
        if name != "core/FileInput.tsx":
            found = re.findall(r"""<File(?:Input|Button)\b(?:(?!/>|<File).)*?\bkind="(\w+)\"""", text, re.S)
            assert len(found) == len(re.findall(r"<File(?:Input|Button)\b", text)), f"{name}: name the kind of file"
            used.update(found)
        used.update(re.findall(r"use(?:FileCheck|UploadKind)\('(\w+)'\)", text))
    assert used <= {name.lower() for name in KINDS}


def test_dropped_files_are_checked_like_the_others():
    drops = {name for name, text in _pages().items() if re.search(r"dataTransfer\??\.files", text)}
    assert drops and all("useFileCheck(" in _pages()[name] for name in drops), "Pass dropped files through useFileCheck."


def test_no_page_writes_a_size_limit():
    """An administrator can change some of them on the server."""
    for name, text in _pages().items():
        code = re.sub(r"/\*.*?\*/|//[^\n]*", "", text, flags=re.S)
        assert not re.search(r"\b\d+ ?MB\b", code), f"{name}: the kind of file says its size"


def test_a_refusal_names_the_files_that_are_taken():
    assert file_types.AGENDA_PDF.refusal == "Send a PDF file"
    assert file_types.CONTRACTOR_INSURANCE.refusal == "Send a PDF, PNG or JPG file"


def test_whoever_runs_the_accessibility_checks_logs_an_override_when_the_file_is_saved():
    """The check runs before the file is saved, and a later question may still keep the file out."""
    checks = {name for name, text in _python().items() if re.search(r"pdf_companions\.enforce_(?:pdf|document)_upload_policy\b", text)}
    logs = {name for name, text in _python().items() if "pdf_companions.record_override(" in text}
    assert checks and checks == logs, "Call pdf_companions.record_override() in the transaction that saves the file."


def test_a_box_for_residents_leaves_out_what_the_server_cannot_clean():
    """Private details cannot be removed from these. A phone sends .jpg when .heic is not offered."""
    boxes = file_types.kinds_for_the_browser()
    assert set(boxes) == {name.lower() for name in KINDS}
    evidence, photo, staff = boxes["complaint_evidence"], boxes["work_order_photo"], boxes["complaint_file"]
    assert set(str(staff["accept"]).split(",")) - set(str(evidence["accept"]).split(",")) == {".heic", ".doc", ".xls"}
    assert photo == {
        "accept": ".jpg,.jpeg,.png,.webp", "types": "JPG, PNG or WEBP", "size": "8 MB or smaller", "max_bytes": 8 * 1024 * 1024,
        "too_large": "The file must be 8 MB or smaller", "smaller": None,
        "wrong_type": "Send a JPG, PNG, WEBP or HEIC file", "not_offered": ".heic",
    }


def test_the_code_import_box_says_both_limits(monkeypatch):
    limit_size(monkeypatch, "CODE_PDF", 50 * 1024 * 1024)
    box = file_types.kinds_for_the_browser()["code_import"]
    assert box["size"] == "PDF 50 MB or smaller, ZIP 100 MB or smaller"
    assert (box["max_bytes"], box["too_large"]) == (100 * 1024 * 1024, "The file must be 100 MB or smaller")
    assert box["smaller"] == {"accept": ".pdf", "max_bytes": 50 * 1024 * 1024, "too_large": "The file must be 50 MB or smaller"}


def test_a_box_lets_through_the_files_the_server_explains():
    """The server says of these what to send instead, which is more use than "send a PDF"."""
    assert file_types.kinds_for_the_browser()["complaint_evidence"]["not_offered"] == ".heic,.doc,.xls"


def test_the_browser_is_sent_everything_that_is_said_about_a_box(anon_client):
    """What the model of the answer does not name is not sent: a wrong file then got no message."""
    sent = ok(anon_client.get("/api/branding"))["upload_kinds"]
    assert sent == file_types.kinds_for_the_browser()


def test_several_files_are_sent_by_one_function():
    """core/sendEach.ts: a file that is refused is named with the reason, and does not stop the others."""
    several = re.compile(r"for \(const (?:f|file) of (?:(?!\n {2}\}).)*?\b(?:api|uploadFile|publicFetch|uploadDoc)\b[<(]", re.S)
    assert [name for name, text in _pages().items() if several.search(text)] == [], "Use sendEach."
