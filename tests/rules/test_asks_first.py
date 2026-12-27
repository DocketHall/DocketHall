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

"""An action that cannot be undone, or that reaches many people, asks first: docs/decisions/0004-one-owner-per-rule.md.

Each risky route calls `ask_first`, or stands in one of the three lists below. A new one fails until it does.
"""

import re

from tests.support.call_graph import reaches, routes
from tests.support.paths import REPO

# Nothing to ask: the same person can put it back. Name the control that does it, and mean both the record and its effects.
_UNDONE_BY = {
    "modules/agendas/live_meeting.py:cancel_signup": "Sign up to speak, on the page of the meeting",
    "modules/spots/routes.py:release_order": "Choose the spots again, on the same page",
    "pdf_accessibility/web_version_routes.py:unpublish_companion": "Publish, on the same screen",
    "registry_routes.py:apply_module_preset": "The switches of the modules, on the same screen; no record is deleted",
}

# A plain delete, for which the question needs nothing that only the server knows. The screen asks, with `confirmAction`.
_SCREEN_ASKS = {
    "ai_assistant/settings_routes.py:delete_ai_config": "admin/integrations/useGeminiSettings.ts",
    "backup/storage_admin.py:delete_storage_object": "admin/backup/StorageFilesPanel.tsx",
    "branding.py:delete_branding_logo": "admin/preferences/useBrandingImages.ts",
    "branding.py:delete_branding_hero": "admin/preferences/useBrandingImages.ts",
    "docs.py:delete_doc": "core/HelpDocsPage.tsx",
    "integrations/google_cloud.py:delete_google_cloud_config": "admin/integrations/useGoogleSettings.ts",
    "integrations/print_mail.py:delete_print_mail_config": "admin/integrations/usePrintMail.ts",
    "integrations/smtp_settings.py:delete_email_config": "admin/integrations/useEmailSettings.ts",
    "modules/codification/routes.py:delete_chapter": "modules/codification/admin/ChapterActions.tsx",
    "modules/codification/routes.py:delete_section": "modules/codification/admin/SectionRows.tsx",
    "modules/gallery/routes.py:delete_album": "modules/gallery/useAlbumActions.ts",
    "modules/gallery/routes.py:delete_photo": "modules/gallery/usePhotoActions.ts",
    "modules/permits/catalog_routes.py:delete_permit_type": "modules/permits/catalog/CategoryHeader.tsx",
    "modules/permits/catalog_routes.py:delete_permit_use": "modules/permits/catalog/ItemRow.tsx",
    "modules/permits/compliance.py:delete_compliance_program": "modules/permits/ComplianceProgramList.tsx",
    "modules/permits/contractor_document_routes.py:delete_contractor_document": "modules/permits/contractors/ContractorDocRow.tsx",
    "modules/permits/contractor_routes.py:delete_contractor": "modules/permits/contractors/ContractorRow.tsx",
    "modules/permits/documents.py:delete_permit_document": "modules/permits/tabs/PermitDocumentsTab.tsx",
    "modules/permits/fee_routes.py:delete_fee_entry": "modules/permits/tabs/FeeLedgerTable.tsx",
    "modules/permits/inspections.py:delete_inspection": "modules/permits/tabs/PermitInspectionsTab.tsx",
    "modules/permits/link_routes.py:delete_permit_link": "modules/permits/workspace/LinkedPermits.tsx",
    "modules/permits/routes.py:delete_permit": "modules/permits/MyPermitsPage.tsx",
    "modules/permits/workflow_routes.py:delete_workflow_step": "modules/permits/tabs/WorkflowStepsTable.tsx",
    "modules/spots/routes.py:delete_map": "modules/spots/SpotMapsPanel.tsx",
    "modules/spots/routes.py:delete_group": "modules/spots/SpotMapsPanel.tsx",
    "modules/spots/routes.py:delete_period": "modules/spots/SpotPeriodsPanel.tsx",
    "modules/utilities/accounts.py:delete_utility_account": "modules/utilities/UtilityAccountsTab.tsx",
    "my_account.py:delete_my_address": "core/myAccount/AddressesCard.tsx",
    "payments/bills.py:delete_bill": "core/billing/useBillActions.ts",
    "pdf_accessibility/review_routes.py:remove_human_review": "admin/pdfAccessibility/useAuditActions.ts",
    "residency_routes.py:withdraw_request": "core/myAccount/AddressesCard.tsx",
    "sso.py:delete_o365_config": "admin/integrations/useO365Settings.ts",
    "subscriptions.py:delete_subscriber": "admin/integrations/useSubscribers.ts",
    "users.py:delete_user": "admin/users/UserActions.tsx",
    "webhooks.py:delete_webhook": "admin/integrations/WebhooksTab.tsx",
}

# ===================================================================================================================
# STILL TO DO: these must call ask_first and do not yet. Shorten this list, never add to it.
# ===================================================================================================================
_DO_NOT_ASK_YET = {
    # bills, fees and utilities
    "modules/permits/fee_routes.py:update_fee_entry",
    "modules/utilities/accounts.py:transfer_utility_account",
    "modules/utilities/billing_routes.py:apply_utility_late_fees",
    "modules/utilities/billing_routes.py:email_utility_batch",
    "modules/utilities/imports.py:import_utility_csv",
    "modules/utilities/mailing.py:mail_utility_batch",
    "modules/utilities/tax_certification.py:mark_tax_certification_applied",
    "payments/bill_import_routes.py:import_bills_csv",
    "payments/bills.py:update_bill",
    "payments/late_fees.py:apply_late_fees",
    "payments/late_fees.py:update_billing_automation_settings",
    "payments/refunds.py:record_bill_refund",
    "payments/refunds.py:reopen_bill",
    # permits
    "modules/permits/certificates.py:issue_certificate_without_passing",
    "modules/permits/compliance_certificate.py:issue_compliance_certificate_without_passing",
    "modules/permits/contractor_document_routes.py:delete_contractor_coi",
    "modules/permits/operational_report.py:trigger_daily_digest",
    "modules/permits/parcels.py:delete_parcel",
    "modules/permits/reminder_routes.py:send_compliance_program_reminders",
    "modules/permits/reminder_routes.py:send_contractor_renewal_reminders",
    "modules/permits/revocation_routes.py:revoke_permit",
    "modules/permits/spreadsheet_imports.py:import_contractors_csv",
    "modules/permits/spreadsheet_imports.py:import_historical_permits_csv",
    "modules/permits/spreadsheet_imports.py:import_parcels_csv",
    # reservations of spots
    "modules/spots/routes.py:cancel_booking",
    "modules/spots/routes.py:release_unpaid_order",
    "modules/spots/routes.py:release_unpaid_orders",
    # administration and the City Code
    "backup/archive.py:import_archive",
    "backup/offsite.py:trigger_retention_policies",
    "backup/storage_admin.py:purge_orphaned_storage",
    "modules/codification/bulk_actions.py:bulk_section_action",
    "modules/codification/bulk_import.py:import_code_pdfs",
    "modules/codification/bulk_import.py:import_code_tree",
    "modules/codification/bulk_import.py:import_code_urls",
    "modules/codification/bulk_workers.py:bulk_import_linked_pdfs",
    "modules/codification/routes.py:create_section",
    "modules/codification/routes.py:update_section",
    "modules/codification/section_text.py:split_section_into_children_endpoint",
    "notifications.py:resolve_all_notifications",
    "pdf_accessibility/web_version_routes.py:delete_companion",
    "sla.py:trigger_sla_digest",
}
# ============================================================================================= end of the list to shorten

# Asks in a function that another module offers, which reaches() cannot follow.
_ASKS_THROUGH_AN_OFFER = {
    "modules/agendas/item_filing.py:adopt_ordinance_to_code": "modules/codification/adoption.py:adopt_into_code",
}

# Forgives or moves money by a change of status, which neither its name nor its address says.
_MONEY = {
    "modules/permits/fee_routes.py:add_fee_entry",
    "modules/permits/fee_routes.py:update_fee_entry",
    "modules/reservations/program_routes.py:update_program_registration",
    "modules/reservations/routes.py:update_reservation",
    "payments/bills.py:record_partial_or_full_payment",
    "payments/bills.py:update_bill",
    "payments/late_fees.py:update_billing_automation_settings",
}
_RISKY_WORDS = re.compile(
    r"merge|split|certif|purge|retention|refund|reopen|release|transfer|adopt|bulletin|reminders|digest|late.fees"
    r"|import|bulk|batch|preset|resolve.all|publish|revoke|cancel"
)


def _is_risky(function: str, route: str) -> bool:
    name = function.split(":")[1]
    if route.startswith("GET") or name.startswith("preview"):
        return False
    return (
        route.startswith("DELETE") or function in _MONEY or bool(_RISKY_WORDS.search(f"{route} {name}"))
        or reaches(function, "subscriptions.py:notify_topic_subscribers")
    )


def test_a_risky_route_asks_first_or_says_why_not():
    risky = {function for function, route in routes().items() if _is_risky(function, route)}
    asks = {function for function in risky if reaches(_ASKS_THROUGH_AN_OFFER.get(function, function), "ask_first.py:ask_first")}
    listed = [*_UNDONE_BY, *_SCREEN_ASKS, *_DO_NOT_ASK_YET]
    assert len(listed) == len(set(listed)), "One route stands in two lists"
    missing = sorted(risky - asks - set(listed))
    assert not missing, f"Call ask_first(), or name the control that undoes it in _UNDONE_BY: {missing}"
    assert not (gone := sorted(set(listed) - risky)), f"Not a risky route any more, take it off its list: {gone}"
    assert not (now := sorted(asks & {*_DO_NOT_ASK_YET, *_SCREEN_ASKS})), f"The server asks now, take it off its list: {now}"


def test_the_screen_does_ask_before_a_plain_delete():
    web, all_routes = REPO / "web" / "src", routes()
    for function, screen in _SCREEN_ASKS.items():
        assert all_routes[function].startswith("DELETE"), f"The server has to ask: {function}"
        assert "confirmAction(" in (web / screen).read_text(encoding="utf-8"), f"{screen} does not ask before {function}"


def test_a_risky_route_is_found_by_its_method_its_name_or_what_it_calls():
    assert _is_risky("x.py:remove", "DELETE /x")
    assert _is_risky("x.py:join", "POST /x/merge")
    assert _is_risky("modules/records/document_routes.py:update_record", "PATCH /x")
    assert not _is_risky("x.py:preview_import", "POST /x/import/preview")
    assert not _is_risky("x.py:list_imports", "GET /x/import")
    assert not _is_risky("modules/gallery/public_routes.py:like_public_photo", "POST /x")
