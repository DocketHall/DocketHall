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

"""What an archive holds: its format and the tables, in the order they are restored."""
from ..registry.module_parts import BackupTable
from ..registry import get_module_backup_tables


BACKUP_FORMAT = "dockethall-backup-v2"


# Core table definitions in foreign-key dependency order.
# (table_name, columns, jsonb_columns, has_serial_id)
# Tables added by a migration, so a restore accepts an archive without them.
_OPTIONAL_CORE_TABLES: set[str] = {"user_addresses", "address_verifications", "residency_settings", "storage_removals"}

# Left out of an archive without accounts, and kept as they are when one is restored.
_ACCOUNT_TABLES = {"users", "user_addresses", "address_verifications"}

# agenda_packet_queue is left out: a packet that is missing is made when somebody opens it.
# agenda_pdf_sizes is left out: a size that is missing is noted when somebody opens the PDF.
# agenda_scan_queue is left out: a scan that still waited is then found by its meeting and not by its words.
# agenda_document_texts is left out: the attachments are read again after a restore.
# core_outbox is deliberately left out: its rows are waiting messages (bodies may hold one-time links)
# that would be sent again after a restore.
_CORE_TABLES: list[BackupTable] = [
    (
        # Nothing reads preferred_contact any more. It is kept so that a backup holds every column.
        "users",
        ["id", "username", "email", "first_name", "last_name", "title", "password_hash", "role", "permissions", "is_active", "is_default_password", "created_at", "last_login_at", "sso_subject", "email_verified", "totp_secret", "totp_enabled", "totp_last_step", "phone", "preferred_contact"],
        {"permissions"},
        True,
    ),
    (
        "user_addresses",
        [
            "id", "user_id", "label", "line1", "line2", "city", "state", "zip_code", "connection", "is_mailing",
            "created_at", "updated_at",
        ],
        set(),
        True,
    ),
    (
        "address_verifications",
        [
            "id", "user_id", "address_id", "address_text", "household_key", "connection", "lives_there", "status",
            "proof_kind", "proof_file_key", "proof_file_name", "reason", "requested_at", "decided_by", "decided_at", "expires_on",
        ],
        set(),
        True,
    ),
    (
        "residency_settings",
        ["id", "enabled", "connections", "must_live_there", "owner_years", "renter_years", "updated_at"],
        set(),
        False,
    ),
    (
        "site_settings",
        [
            "id", "city_title", "city_name", "city_timezone", "city_logo_key", "hero_image_key",
            "backup_reminder_days", "last_backup_at", "alert_enabled", "alert_level", "alert_title",
            "alert_message", "alert_link_url", "alert_link_label", "footer_text", "footer_important_numbers",
            "city_website_url", "city_website_label", "directory_url", "directory_label", "theme_primary",
            "theme_secondary", "theme_tint", "theme_bg", "theme_surface", "theme_header_bg", "theme_footer_bg",
            "home_heading", "home_intro_body", "home_blog_enabled", "home_blog_count", "home_blog_style",
            "home_blog_position", "home_blog_heading", "home_hidden_cards", "updated_at", "office_address", "office_phone",
            "records_law_name",
        ],
        {"home_hidden_cards"},
        False,
    ),
    (
        "core_modules",
        ["module_id", "enabled", "features", "updated_at"],
        {"features"},
        False,
    ),
    (
        "core_integrations",
        ["provider", "enabled", "api_key", "project_id", "config", "validated_at", "last_status", "updated_by", "updated_at"],
        {"config"},
        False,
    ),
    (
        "core_sla_rules",
        ["rule_key", "label", "module_id", "target_days", "warning_days", "escalation_email", "auto_escalate", "enabled", "updated_by", "updated_at"],
        set(),
        False,
    ),
    (
        "outbound_webhooks",
        ["id", "name", "target_url", "secret", "events", "enabled", "created_by", "created_at", "updated_at"],
        {"events"},
        True,
    ),
    (
        "outbound_webhook_deliveries",
        ["id", "webhook_id", "event_type", "payload", "status_code", "response_body", "success", "error_message", "delivered_at"],
        {"payload"},
        True,
    ),
    (
        "public_subscriptions",
        ["id", "email", "topic", "token", "is_active", "created_at", "phone", "sms_enabled", "unsubscribed_at"],
        set(),
        True,
    ),
    (
        "newsletter_issues",
        [
            "id", "slug", "topic", "subject", "subtitle", "window_start", "window_end", "sections_json",
            "rendered_html", "rendered_text", "status", "scheduled_for", "sent_at", "recipient_count",
            "created_by", "sent_by", "created_at", "updated_at",
        ],
        set(),
        True,
    ),
    ("first_publications", ["topic", "item_id", "published_at"], set(), False),
    (
        "user_notification_resolutions",
        ["user_id", "item_key", "resolved_at"],
        set(),
        False,
    ),
    (
        "accessible_html_companions",
        [
            "id", "source_type", "source_id", "source_object_key", "source_sha256",
            "source_page_count", "title", "language", "html_content", "plain_text",
            "generation_method", "used_ocr", "ai_model", "review_notes", "status",
            "reviewed_by", "reviewed_at", "published_at", "created_by", "created_at", "updated_at",
            "publication", "keep_pdf_reason", "gaps",
        ],
        {"review_notes", "gaps"},
        True,
    ),
    (
        "pdf_triage_status",
        [
            "source_type", "source_id", "triage_status", "exempt_reason",
            "source_sha256", "updated_by", "updated_at", "exemption_type", "document_date", "conditions",
        ],
        {"conditions"},
        False,
    ),
    (
        "pdf_remediation_requests",
        [
            "id", "source_type", "source_id", "document_title", "document_url",
            "requester_name", "requester_email", "notes", "status", "sla_target_days",
            "due_at", "resolution_note", "resolved_by", "resolved_at", "created_at", "updated_at",
            "requester_phone",
        ],
        set(),
        True,
    ),
    (
        "pdf_accessibility_settings",
        [
            "id", "publish_policy", "remediation_sla_days", "updated_by", "updated_at", "compliance_date",
            "contact_name", "contact_title", "contact_phone", "contact_email", "remediation_target",
        ],
        set(),
        False,
    ),
    (
        "pdf_original_versions",
        ["id", "source_type", "source_id", "object_key", "sha256", "size_bytes", "created_by", "created_at", "repaired_sha256"],
        set(),
        True,
    ),
    (
        "pdf_conversions",
        ["source_type", "source_id", "html_sha256", "source_sha256", "used_ocr", "warnings", "created_at"],
        {"warnings"},
        False,
    ),
    (
        "pdf_human_reviews",
        ["source_type", "source_id", "source_sha256", "reviewed_by", "note", "reviewed_at"],
        set(),
        False,
    ),
    ("core_job_runs", ["job_key", "last_run_at", "last_error", "run_on", "tries"], set(), False),
    (
        "core_audit_log",
        ["id", "actor_username", "action", "target_type", "target_id", "summary", "created_at"],
        set(),
        True,
    ),
    (
        "core_help_guides",
        ["id", "slug", "title", "category", "audience", "sort_order", "body", "is_published", "base_hash", "updated_by", "created_at", "updated_at"],
        set(),
        True,
    ),
    (
        "municipal_bills",
        [
            "id", "reference_number", "bill_type", "account_number", "payer_name", "payer_email",
            "service_address", "description", "amount_due_cents", "due_date", "payment_status", "paid_at",
            "payment_method", "payment_ref", "notes", "created_by", "created_at", "updated_at",
            "line_items", "amount_paid_cents", "late_fee_applied", "gl_account_code",
            "notice_held", "utility_account_id", "last_notice_on", "waived_on_revocation",
        ],
        {"line_items", "statement_meta"},  # the second is in a backup from before the statements had a table
        True,
    ),
    (
        "citation_bills",
        ["bill_id", "citation_fine_cents", "dispute_status", "dispute_notes", "dispute_contact_email", "dispute_contact_phone"],
        set(),
        False,
    ),
    (
        "utility_statements",
        [
            "bill_id", "statement_meta", "batch_id", "rolled_into", "carried_from", "carried_debt_cents", "carried_credit_cents",
            "carried_off_cents", "credit_given_cents", "mail_provider", "mail_job_id", "mail_status", "mailed_at",
        ],
        {"statement_meta"},
        False,
    ),
    (
        "bill_transactions",
        [
            "id", "bill_id", "kind", "amount_cents", "payment_method",
            "payment_ref", "reason", "recorded_by", "created_at",
        ],
        set(),
        True,
    ),
    (
        "billing_automation_settings",
        [
            "id", "auto_late_fees_enabled", "grace_days", "flat_fee_cents",
            "percent_fee", "delinquency_notice_days", "send_emails", "updated_at",
        ],
        set(),
        False,
    ),
    (
        "stripe_processed_sessions",
        ["session_id", "item_type", "item_id", "processed_at"],
        set(),
        False,
    ),
    (
        "unapplied_payments",
        [
            "id", "session_id", "item_type", "item_id", "bill_type", "reference_number",
            "amount_cents", "currency", "reason", "status", "resolution", "resolution_note",
            "resolved_by", "resolved_at", "created_at",
        ],
        set(),
        True,
    ),
    (
        "payment_reversals",
        [
            "id", "stripe_id", "kind", "session_id", "item_type", "item_id", "bill_type", "reference_number",
            "amount_cents", "currency", "reason", "status", "resolution_note", "resolved_by", "resolved_at", "created_at",
        ],
        set(),
        True,
    ),
    (
        "storage_removals",
        ["object_key", "queued_at", "attempts", "next_attempt_at", "last_error"],
        set(),
        False,
    ),
    (
        "schema_migrations",
        ["version", "name", "applied_at"],
        set(),
        False,
    ),
]


def get_export_tables() -> list[BackupTable]:
    return _CORE_TABLES + get_module_backup_tables()
