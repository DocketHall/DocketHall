"""Exemptions of preexisting documents confirmed under the earlier, narrower conditions must be confirmed again."""
from app import startup, tenancy
from tests.support.backup import download_archive, restore
from tests.support.payments import ok, sql

EARLIER = '{"posted_before_compliance_date": true, "not_in_current_use": true}'
NOW = '{"posted_before_compliance_date": true, "not_used_and_not_instructions": true}'
ARCHIVED = '{"kept_for_reference": true, "unchanged_since_archiving": true}'


def exempt_as(source_id, kind, conditions):
    sql(
        "INSERT INTO pdf_triage_status (source_type, source_id, triage_status, exempt_reason, updated_by, exemption_type, "
        "conditions) VALUES ('record', %s, 'archived_exempt', 'Old minutes', 'clerk', %s, %s::jsonb)",
        source_id, kind, conditions,
    )


def state(source_id):
    return sql("SELECT triage_status FROM pdf_triage_status WHERE source_type = 'record' AND source_id = %s", source_id)[0]


def noted():
    return sql(
        "SELECT count(*), max(target_id), max(summary) FROM core_audit_log WHERE action = 'pdf.exemption_withdrawn'"
    )


def start_again():
    for slug, schema in tenancy.all_cities():
        startup.bootstrap_tenant_schema(slug, schema)


def make_exemptions():
    exempt_as(1, "preexisting_document", EARLIER)
    exempt_as(2, "preexisting_document", NOW)
    exempt_as(3, "archived_web", ARCHIVED)


def check_only_the_earlier_one_ended():
    assert (state(1), state(2), state(3)) == ("archive_candidate", "archived_exempt", "archived_exempt")
    count, target, summary = noted()
    assert (count, target) == (1, "1")
    assert "record #1" in summary and "clerk" in summary and "Old minutes" in summary


def forget_the_update():
    """The city as it was before the migration."""
    sql("DELETE FROM schema_migrations WHERE version = '0009'")


def test_an_upgrade_ends_only_the_earlier_confirmations_once(api_client):
    make_exemptions()
    forget_the_update()
    start_again()
    check_only_the_earlier_one_ended()
    start_again()
    assert noted()[0] == 1


def test_an_older_backup_does_not_bring_them_back(admin_client):
    make_exemptions()
    forget_the_update()
    archive = download_archive(admin_client, include_users=False)  # so that the administrator stays signed in
    sql("INSERT INTO schema_migrations (version, name) VALUES ('0009', 'reconfirm_preexisting_document_exemptions')")
    ok(restore(admin_client, archive))
    check_only_the_earlier_one_ended()
