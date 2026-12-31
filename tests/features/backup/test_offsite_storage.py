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

"""Scheduled backups to storage outside the city: which address is called, and how its key is kept."""

import ipaddress
import re
import socket

import pytest
from botocore.exceptions import HTTPClientError

from tests.support.payments import ok, sql
from tests.support.questions import agree

SECRET = "s3cret-storage-key"
OUTSIDE = {"target_type": "s3_compatible", "s3_endpoint": "https://s3.example.com", "s3_bucket": "city-backups", "s3_access_key": "city"}


@pytest.fixture
def not_encrypted(admin_client):
    """Encryption is on until staff turn it off. These tests are about other things."""
    ok(agree(admin_client, "PUT", "/api/backup/policy", json={"encrypt_archives": False}))


class Stopped(Exception):
    pass


@pytest.fixture()
def network(monkeypatch):
    """No connection is made. `network(...)` sets the addresses the name gives, one per lookup; `.called` holds those connected to."""
    monkeypatch.delenv("ALLOW_PRIVATE_S3_ENDPOINT", raising=False)
    answers = []

    def look_up(host, port, *_args, **_kwargs):
        try:
            address = str(ipaddress.ip_address(host))
        except ValueError:
            address = answers.pop(0) if len(answers) > 1 else answers[0]
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, port or 0))]

    def connect(_self, address):
        setup.called.append(address)
        raise Stopped

    def setup(*addresses):
        answers[:] = addresses

    setup.called = []
    monkeypatch.setattr(socket, "getaddrinfo", look_up)
    monkeypatch.setattr(socket.socket, "connect", connect)
    return setup


def test_the_checked_address_is_the_one_called(network):
    """The name may point somewhere else a moment after it was checked."""
    from app.backup.offsite import _get_offsite_s3_client

    network("93.184.216.34", "127.0.0.1")
    client, bucket, _ = _get_offsite_s3_client(OUTSIDE, SECRET)
    with pytest.raises(HTTPClientError):
        client.bucket_exists(bucket)
    assert set(network.called) == {("93.184.216.34", 443)}


def test_an_address_that_became_private_is_refused_at_the_next_backup(network):
    from app.backup.offsite import _get_offsite_s3_client

    network("10.0.0.5")
    with pytest.raises(ValueError, match="non-public"):
        _get_offsite_s3_client(OUTSIDE, SECRET)
    assert network.called == []


def test_an_outside_backup_is_never_sent_unencrypted(network):
    """The policy may have been saved while the server still allowed it."""
    from app.backup.offsite import _get_offsite_s3_client

    network("93.184.216.34")
    with pytest.raises(ValueError, match="require TLS"):
        _get_offsite_s3_client({**OUTSIDE, "s3_secure": False}, SECRET)
    assert network.called == []


def test_backups_go_to_the_kind_of_storage_that_was_chosen(admin_client, network):
    network("93.184.216.34")
    saved = ok(agree(admin_client, "PUT", "/api/backup/policy", json=OUTSIDE))["policy"]
    assert {k: saved[k] for k in OUTSIDE} == OUTSIDE
    assert ok(agree(admin_client, "PUT", "/api/backup/policy", json={"target_type": "elsewhere"}))["policy"]["target_type"] == "local_s3"


def test_other_settings_can_be_saved_while_the_saved_address_is_unusable(admin_client, network):
    """An address is checked when it is changed, so a name that stops working does not lock the rest of the policy."""
    network("93.184.216.34")
    ok(agree(admin_client, "PUT", "/api/backup/policy", json=OUTSIDE))
    network("10.0.0.5")
    saved = ok(agree(admin_client, "PUT", "/api/backup/policy", json={"retain_backups_count": 5}))["policy"]
    assert (saved["retain_backups_count"], saved["s3_endpoint"]) == (5, OUTSIDE["s3_endpoint"])


class _NewBucket:
    """Storage that says the bucket is not there, and answers a request to make it with `refusal`."""

    def __init__(self, refusal):
        self.refusal = refusal

    def bucket_exists(self, _bucket):
        return False

    def make_bucket(self, _bucket):
        raise OSError(self.refusal)


@pytest.mark.parametrize("refusal", ["AccessDenied", "403 Forbidden"])
def test_a_key_that_may_not_make_buckets_can_still_be_used(refusal):
    from app.backup.offsite import _ensure_offsite_bucket

    _ensure_offsite_bucket(_NewBucket(refusal), "city-backups")


def test_any_other_failure_to_make_the_bucket_is_reported():
    from app.backup.offsite import _ensure_offsite_bucket

    with pytest.raises(OSError, match="InvalidBucketName"):
        _ensure_offsite_bucket(_NewBucket("InvalidBucketName"), "city-backups")


def test_the_settings_of_another_service_are_not_the_backup_policy(admin_client):
    sql("DELETE FROM core_integrations")
    sql("INSERT INTO core_integrations (provider, enabled, config) VALUES ('another_service', TRUE, '{\"retain_backups_count\": 1}')")
    policy = ok(admin_client.get("/api/backup/policy"))["policy"]
    assert (policy["enabled"], policy["retain_backups_count"]) == (False, 30)


def test_the_storage_key_stays_encrypted_and_usable(admin_client, not_encrypted, monkeypatch):
    from app.backup import offsite
    from app.db import pool

    def check():
        assert SECRET not in sql("SELECT row_to_json(i)::text FROM core_integrations i WHERE provider = 'offsite_backup_policy'")[0]
        assert SECRET not in admin_client.get("/api/backup/policy").text
        with pool.connection() as conn:
            assert offsite.load_backup_policy(conn)[1] == SECRET

    ok(agree(admin_client, "PUT", "/api/backup/policy", json={"s3_secret_key": SECRET}))
    check()
    ok(admin_client.post("/api/backup/run-offsite"))
    check()
    ok(agree(admin_client, "POST", "/api/backup/run-retention"))
    check()

    def fail(**_):
        raise OSError(f"refused by 10.0.0.7 with key {SECRET}")

    monkeypatch.setattr(offsite, "build_backup_zip", fail)
    res = admin_client.post("/api/backup/run-offsite")
    assert res.status_code == 502
    assert SECRET not in res.text and "10.0.0.7" not in res.text
    check()


def test_how_often_backups_run_is_daily_or_weekly(admin_client):
    def saved(how_often):
        return ok(agree(admin_client, "PUT", "/api/backup/policy", json={"schedule_frequency": how_often}))["policy"]["schedule_frequency"]

    assert (saved("weekly"), saved("hourly")) == ("weekly", "daily")


def test_only_outside_storage_must_use_tls(admin_client, monkeypatch):
    monkeypatch.delenv("ALLOW_PRIVATE_S3_ENDPOINT", raising=False)
    refused = admin_client.put("/api/backup/policy", json={"target_type": "s3_compatible", "s3_secure": False})
    assert (refused.status_code, refused.json()["detail"]) == (400, "Public S3-compatible backups require TLS (s3_secure=true)")
    ok(agree(admin_client, "PUT", "/api/backup/policy", json={"target_type": "local_s3", "s3_secure": False}))


def test_an_archive_password_has_at_least_twelve_characters(admin_client):
    assert admin_client.put("/api/backup/policy", json={"archive_password": "x" * 11}).status_code == 400
    ok(agree(admin_client, "PUT", "/api/backup/policy", json={"archive_password": "x" * 12}))


def test_a_bucket_that_is_already_there_is_not_made_again():
    from app.backup.offsite import _ensure_offsite_bucket

    class Bucket(_NewBucket):
        def bucket_exists(self, _bucket):
            return True

    _ensure_offsite_bucket(Bucket("BucketAlreadyOwnedByYou"), "city-backups")


def test_a_failed_backup_gives_the_code_the_storage_service_gave(admin_client, not_encrypted, monkeypatch):
    from app.backup import offsite

    class Refused(Exception):
        response = {"Error": {"Code": "NoSuchBucket"}}

    def fail(**_):
        raise Refused

    monkeypatch.setattr(offsite, "build_backup_zip", fail)
    res = admin_client.post("/api/backup/run-offsite")
    assert res.status_code == 502 and "(NoSuchBucket)" in res.json()["detail"]
    assert "(NoSuchBucket)" in ok(admin_client.get("/api/backup/policy"))["policy"]["last_offsite_error"]


class _Refused(Exception):
    """What the storage service answers when the key may not do something."""

    response = {"Error": {"Code": "AccessDenied"}}

    def __init__(self, operation_name):
        super().__init__(operation_name)
        self.operation_name = operation_name


def _backup_items(client):
    return [i for i in ok(client.get("/api/notifications/pending"))["items"] if i["category"] == "backup"]


def test_a_failing_offsite_backup_is_an_action_item_until_one_works(admin_client, not_encrypted, applicant_client, monkeypatch):
    from app.backup import offsite

    assert _backup_items(admin_client) == []
    real = offsite.build_backup_zip

    def refused(**_):
        raise _Refused("PutObject")

    monkeypatch.setattr(offsite, "build_backup_zip", refused)
    res = admin_client.post("/api/backup/run-offsite")
    assert res.status_code == 502 and "(AccessDenied on PutObject)" in res.json()["detail"]
    [item] = _backup_items(admin_client)
    assert item["detail"].startswith("Offsite backup failed (AccessDenied on PutObject). The saved access key is not allowed")
    assert (item["severity"], item["route"]) == ("urgent", "#preferences-backup/offsite")
    def checklist():
        return next(c for c in ok(admin_client.get("/api/backup/readiness"))["checks"] if c["id"] == "backup")

    # The launch checklist does not call it done either, once copies are scheduled.
    assert checklist()["problem"] == ""
    sql("UPDATE core_integrations SET enabled = TRUE, config = config || '{\"enabled\": true}' WHERE provider = 'offsite_backup_policy'")
    check = checklist()
    assert (check["done"], check["problem"], check["route"]) == (False, "The last offsite backup failed.", "/app/preferences-backup/offsite")
    assert re.fullmatch(r"backup-offsite-\d+", item["key"])
    assert _backup_items(applicant_client) == []

    ok(admin_client.post("/api/notifications/resolve", json={"item_key": item["key"]}))
    assert _backup_items(admin_client) == []

    monkeypatch.setattr(offsite, "build_backup_zip", real)
    ok(admin_client.post("/api/backup/run-offsite"))
    sql("DELETE FROM user_notification_resolutions")
    assert _backup_items(admin_client) == []


def test_a_copy_that_was_saved_is_not_a_failure_when_old_ones_cannot_be_deleted(admin_client, not_encrypted, monkeypatch):
    from app.backup import offsite

    def refused(*_):
        raise _Refused("ListObjectsV2")

    monkeypatch.setattr(offsite, "_prune_snapshots", refused)
    done = ok(admin_client.post("/api/backup/run-offsite"))
    assert done["pruned_snapshots"] == 0
    assert done["warning"] == "The new copy was saved, but older copies could not be deleted (AccessDenied on ListObjectsV2)."
    policy = ok(admin_client.get("/api/backup/policy"))["policy"]
    assert policy["last_offsite_key"] == done["object_key"] and not policy.get("last_offsite_error")
    assert "older copies could not be deleted" in policy["last_backup_warning"]
    assert _backup_items(admin_client) == []


def test_an_address_inside_the_server_is_refused_when_it_is_typed(admin_client, network):
    network("10.0.0.5")
    assert agree(admin_client, "PUT", "/api/backup/policy", json=OUTSIDE).status_code == 400
    assert ok(admin_client.get("/api/backup/policy"))["policy"]["s3_endpoint"] == ""
