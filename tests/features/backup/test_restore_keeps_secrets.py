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

"""A restore keeps the passwords, keys and two-factor settings the server has, and lists what it could not."""

import io
import json
import zipfile
from datetime import datetime

from tests.support.backup import download_archive, rebuild, restore, rows
from tests.support.payments import ok, sql

_NEW_SERVER = (
    "UPDATE core_integrations SET api_key = '', config = config - 'webhook_secret' - 'archive_password' "
    "- 's3_access_key'"
)


def save(provider, key="enc:v1:key", *, project="", enabled=True, **config):
    sql("INSERT INTO core_integrations (provider, enabled, api_key, project_id, config) VALUES (%s, %s, %s, %s, %s) "
        "ON CONFLICT (provider) DO UPDATE SET enabled = EXCLUDED.enabled, api_key = EXCLUDED.api_key, "
        "project_id = EXCLUDED.project_id, config = EXCLUDED.config",
        provider, enabled, key, project, json.dumps(config))


def saved(provider):
    return sql("SELECT enabled, api_key, config FROM core_integrations WHERE provider = %s", provider)


def add_administrator(name, *, two_factor=True):
    sql("INSERT INTO users (username, email, password_hash, role) "
        "SELECT %s, %s, password_hash, 'admin' FROM users WHERE username = 'admin'", name, f"{name}@example.com")
    if two_factor:
        sql("UPDATE users SET totp_secret = 'enc:v1:totp', totp_enabled = TRUE, totp_last_step = 7 WHERE username = %s", name)


def two_factor(name):
    row = sql("SELECT totp_enabled, totp_secret, totp_last_step FROM users WHERE username = %s", name)
    return row["totp_enabled"], row["totp_secret"], row["totp_last_step"]


def add_webhook():
    sql("INSERT INTO outbound_webhooks (name, target_url, secret, events, enabled) "
        "VALUES ('Clerk feed', 'https://example.com/hook', 'enc:v1:hook', '[]', TRUE)")


def set_up_services():
    save("gmail_smtp", project="city@example.com", smtp_host="smtp.example.com", smtp_port=587)
    save("stripe", project="pk_test", webhook_secret="enc:v1:wh")
    save("offsite_backup_policy", target_type="s3_compatible", s3_access_key="access", archive_password="enc:v1:pw")
    add_webhook()


def restored(admin, archive):
    return ok(restore(admin, archive))["must_reenter"]


def manifest_of(archive):
    with zipfile.ZipFile(io.BytesIO(archive)) as saved_zip:
        return json.loads(saved_zip.read("manifest.json"))


def test_the_archive_notes_what_it_leaves_out_by_name_only(admin_client):
    set_up_services()
    save("meta_ai", key="", client_secret="")
    add_administrator("second")
    add_administrator("third", two_factor=False)
    archive = download_archive(admin_client)
    noted = manifest_of(archive)["secrets_left_out"]
    assert noted["two_factor"] == ["second"]
    assert sorted(noted["integrations"]["offsite_backup_policy"]) == ["api_key", "archive_password", "s3_access_key"]
    assert noted["integrations"]["gmail_smtp"] == ["api_key"]
    assert "meta_ai" not in noted["integrations"]
    with zipfile.ZipFile(io.BytesIO(archive)) as saved_zip:
        everything = b"".join(saved_zip.read(name) for name in saved_zip.namelist())
    assert b"enc:v1:" not in everything


def test_restoring_on_the_same_server_keeps_its_keys_and_two_factor(admin_client):
    set_up_services()
    add_administrator("second")
    archive = download_archive(admin_client)
    assert restored(admin_client, archive) == []
    assert saved("gmail_smtp")["api_key"] == "enc:v1:key"
    assert saved("gmail_smtp")["enabled"] is True
    assert saved("stripe")["config"]["webhook_secret"] == "enc:v1:wh"
    assert saved("stripe")["enabled"] is True
    policy = saved("offsite_backup_policy")
    assert (policy["api_key"], policy["config"]["s3_access_key"], policy["config"]["archive_password"]) == (
        "enc:v1:key", "access", "enc:v1:pw"
    )
    hook = sql("SELECT secret, enabled FROM outbound_webhooks")
    assert (hook["secret"], hook["enabled"]) == ("enc:v1:hook", True)
    assert two_factor("second") == (True, "enc:v1:totp", 7)


def test_restoring_on_a_new_server_lists_everything_to_enter_again(admin_client):
    set_up_services()
    add_administrator("second")
    archive = download_archive(admin_client)
    sql(_NEW_SERVER)
    sql("DELETE FROM outbound_webhooks")
    sql("UPDATE users SET totp_secret = '', totp_enabled = FALSE")
    listed = restored(admin_client, archive)
    assert sorted(listed) == sorted([
        "Email (SMTP) password",
        "Stripe secret key",
        "Stripe webhook signing secret",
        "Offsite storage (S3) keys",
        "Offsite backup archive password",
        "Signing secret of the webhook Clerk feed",
        "Two-factor sign-in for second",
    ])
    assert saved("gmail_smtp")["enabled"] is False
    assert two_factor("second")[0] is False


def test_a_key_is_not_given_to_other_connection_settings(admin_client):
    set_up_services()
    archive = download_archive(admin_client)
    save("gmail_smtp", project="city@example.com", smtp_host="mail.example.org", smtp_port=587)
    save("stripe", project="pk_other", webhook_secret="enc:v1:wh")
    listed = restored(admin_client, archive)
    assert sorted(listed) == ["Email (SMTP) password", "Stripe secret key"]
    assert saved("gmail_smtp")["api_key"] == ""
    assert saved("stripe")["api_key"] == ""
    # A signing secret is only checked here, so it stays.
    assert saved("stripe")["config"]["webhook_secret"] == "enc:v1:wh"


def test_settings_that_send_a_key_nowhere_do_not_matter(admin_client):
    save("gmail_smtp", project="city@example.com", smtp_host="smtp.example.com")
    save("gemini_ai", external_search_urls=[], model="a")
    archive = download_archive(admin_client)
    save("gmail_smtp", project="city@example.com", smtp_host="smtp.example.com", smtp_username="", url=None)
    save("gemini_ai", external_search_urls=["https://example.com"], model="b")
    assert restored(admin_client, archive) == []
    assert saved("gemini_ai")["api_key"] == "enc:v1:key"


def test_a_key_an_archive_does_hold_is_the_one_restored(admin_client):
    save("stripe", webhook_secret="enc:v1:here")
    archive = download_archive(admin_client)
    theirs = [{**r, "api_key": "enc:v1:theirs", "config": {"webhook_secret": "enc:v1:theirs"}}
              for r in rows(archive, "core_integrations") if r["provider"] == "stripe"]
    assert restored(admin_client, rebuild(archive, tables={"core_integrations": theirs})) == []
    assert saved("stripe")["api_key"] == "enc:v1:theirs"
    assert saved("stripe")["config"]["webhook_secret"] == "enc:v1:theirs"


def test_two_factor_is_not_given_to_somebody_else_with_the_same_username(admin_client):
    add_administrator("second")
    archive = download_archive(admin_client)
    sql("UPDATE users SET email = 'another@example.com' WHERE username = 'second'")
    assert restored(admin_client, archive) == ["Two-factor sign-in for second"]
    assert two_factor("second")[0] is False


def test_a_key_the_archive_has_no_settings_for_is_listed(admin_client):
    archive = download_archive(admin_client)
    save("gemini_ai")
    save("meta_ai", key="")
    assert restored(admin_client, archive) == ["Google Gemini key (this backup has no settings for it)"]


def test_an_archive_that_did_not_note_its_secrets_says_so(admin_client):
    save("gmail_smtp")
    save("stripe", enabled=False)
    save("example_crm")
    archive = rebuild(download_archive(admin_client), manifest=lambda m: m.pop("secrets_left_out"))
    sql(_NEW_SERVER)
    listed = restored(admin_client, archive)
    assert listed[0].startswith("This backup does not say which passwords")
    assert listed[1:] == ["Email (SMTP) password"]


def test_the_restored_archive_counts_as_the_latest_backup(admin_client):
    archive = download_archive(admin_client)
    sql("UPDATE site_settings SET last_backup_at = NULL")
    restored(admin_client, archive)
    made = datetime.fromisoformat(manifest_of(archive)["exported_at"])
    assert sql("SELECT last_backup_at FROM site_settings")["last_backup_at"] == made


def test_a_later_backup_date_on_the_server_stays(admin_client):
    archive = download_archive(admin_client)
    sql("UPDATE site_settings SET last_backup_at = '2999-01-01T00:00:00+00:00'")
    unreadable = rebuild(archive, manifest=lambda m: m.update(exported_at="yesterday"))
    restored(admin_client, unreadable)
    assert sql("SELECT last_backup_at FROM site_settings")["last_backup_at"].year == 2999


def test_a_two_factor_setup_that_was_never_finished_is_not_switched_on(admin_client):
    add_administrator("second", two_factor=False)
    sql("UPDATE users SET totp_secret = 'enc:v1:begun' WHERE username = 'second'")
    archive = download_archive(admin_client)
    assert restored(admin_client, archive) == []
    assert two_factor("second")[0] is False


def test_two_factor_with_no_secret_left_on_the_server_is_listed(admin_client):
    add_administrator("second")
    archive = download_archive(admin_client)
    sql("UPDATE users SET totp_secret = '' WHERE username = 'second'")
    assert restored(admin_client, archive) == ["Two-factor sign-in for second"]
    assert two_factor("second")[0] is False


def test_a_second_webhook_to_an_address_with_no_secret_does_not_blank_the_first(admin_client):
    add_webhook()
    sql("INSERT INTO outbound_webhooks (name, target_url, secret, events, enabled) "
        "VALUES ('Old feed', 'https://example.com/hook', '', '[]', FALSE)")
    assert restored(admin_client, download_archive(admin_client)) == []
    assert sql("SELECT secret FROM outbound_webhooks WHERE name = 'Clerk feed'")["secret"] == "enc:v1:hook"
