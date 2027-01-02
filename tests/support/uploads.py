"""Files sent to the server, and what it says of them."""

from app.storage import file_types

# The kind of file that each route takes.
ROUTES = {
    "ask_to_verify": "ADDRESS_PROOF",
    "upload_backlog_document": "AGENDA_FILE", "upload_council_submission_document": "AGENDA_FILE", "upload_document": "AGENDA_FILE",
    "import_past_file": "AGENDA_ARCHIVE",
    "read_past_file_heading": "AGENDA_ARCHIVE",
    "upload_branding_hero": "CITY_BANNER", "upload_branding_logo": "CITY_LOGO",
    "import_claims": "CLAIMS_REPORT", "import_payments": "CLAIMS_REPORT",
    "upload_complaint_document": "COMPLAINT_FILE",
    "upload_contractor_coi": "CONTRACTOR_INSURANCE", "upload_contractor_document": "CONTRACTOR_INSURANCE",
    "upload_my_contractor_coi": "CONTRACTOR_INSURANCE",
    "upload_notice_attachment": "NOTICE_FILE",
    "upload_existing_agenda_packet_pdf": "AGENDA_PDF", "upload_existing_minutes_pdf": "AGENDA_PDF", "upload_section_pdf": "CODE_PDF",
    "upload_historical_survey": "PERMIT_DOCUMENT", "upload_permit_document": "PERMIT_DOCUMENT",
    "upload_foia_fulfillment_file": "RECORD_FILE", "upload_record_file": "RECORD_FILE",
    "save_order_details": "SPOT_APPLICATION",
    "upload_category_image": "WEB_PICTURE", "upload_photo": "WEB_PICTURE", "upload_post_image": "WEB_PICTURE",
    "upload_section_image": "WEB_PICTURE",
    "add_public_311_photo": "WORK_ORDER_PHOTO",
    "import_archive": "BACKUP_ARCHIVE", "upload_media_captions": "CAPTIONS", "import_code_pdfs": "CODE_IMPORT",
    "import_bills_csv": "SPREADSHEET", "import_contractors_csv": "SPREADSHEET", "import_parcels_csv": "SPREADSHEET",
    "import_historical_permits_csv": "SPREADSHEET", "import_utility_csv": "SPREADSHEET",
    "import_mailchimp_csv": "SPREADSHEET",
    "check_uploaded_pdf": "PDF_TO_CHECK", "convert_uploaded_pdf_to_html": "PDF_TO_CHECK",
    "remediate_uploaded_pdf": "PDF_TO_CHECK", "validate_uploaded_pdf_verapdf": "PDF_TO_CHECK",
}


def limit_size(monkeypatch, kind: str, size: int) -> None:
    """Let this kind of file be no larger, so that a test needs no large one."""
    monkeypatch.setattr(getattr(file_types, kind), "max_bytes", size)


def refusal(res) -> tuple[int, str, str]:
    """The status, the box that is marked and the sentence."""
    (problem,) = res.json()["detail"]
    return res.status_code, problem["loc"][-1], problem["msg"]


EMPTY = (400, "file", "The file is empty")
