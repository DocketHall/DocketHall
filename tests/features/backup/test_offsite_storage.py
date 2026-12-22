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
import socket

import pytest
from botocore.exceptions import HTTPClientError

from tests.support.payments import ok, sql

SECRET = "s3cret-storage-key"
OUTSIDE = {"target_type": "s3_compatible", "s3_endpoint": "https://s3.example.com", "s3_bucket": "city-backups", "s3_access_key": "city"}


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
    from app.backup.offsite_and_demo import _get_offsite_s3_client

    network("93.184.216.34", "127.0.0.1")
    client, bucket, _ = _get_offsite_s3_client(OUTSIDE, SECRET)
    with pytest.raises(HTTPClientError):
        client.bucket_exists(bucket)
    assert set(network.called) == {("93.184.216.34", 443)}


def test_an_address_that_became_private_is_refused_at_the_next_backup(network):
    from app.backup.offsite_and_demo import _get_offsite_s3_client

    network("10.0.0.5")
    with pytest.raises(ValueError, match="non-public"):
        _get_offsite_s3_client(OUTSIDE, SECRET)
    assert network.called == []


def test_the_storage_key_stays_encrypted_and_usable(admin_client, monkeypatch):
    from app.backup import offsite_and_demo as offsite
    from app.db import pool

    def check():
        assert SECRET not in sql("SELECT row_to_json(i)::text FROM core_integrations i WHERE provider = 'offsite_backup_policy'")[0]
        assert SECRET not in admin_client.get("/api/backup/policy").text
        with pool.connection() as conn:
            assert offsite._load_backup_policy(conn)[1] == SECRET

    ok(admin_client.put("/api/backup/policy", json={"s3_secret_key": SECRET}))
    check()
    ok(admin_client.post("/api/backup/run-offsite"))
    check()
    ok(admin_client.post("/api/backup/run-retention"))
    check()

    def fail(**_):
        raise OSError(f"refused by 10.0.0.7 with key {SECRET}")

    monkeypatch.setattr(offsite, "_build_backup_zip", fail)
    res = admin_client.post("/api/backup/run-offsite")
    assert res.status_code == 502
    assert SECRET not in res.text and "10.0.0.7" not in res.text
    check()
