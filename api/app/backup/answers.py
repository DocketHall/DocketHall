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

"""What the endpoints in this folder answer. See ``app/answers/__init__.py``."""

from __future__ import annotations

from ..answers import LEFT_OUT, Answer
from .values import ObjectStatus


class BackupStatusOut(Answer):
    reminder_days: int
    last_backup_at: str | None
    days_since_backup: int | None
    overdue: bool


class RestoreResultOut(Answer):
    status: str
    restored_by: str
    includes_users: bool
    row_counts: dict[str, int]
    restored_files: int
    must_reenter: list[str]
    warnings: list[str]


class BackupPolicyOut(Answer):
    enabled: bool
    schedule_frequency: str
    target_type: str
    s3_endpoint: str
    s3_bucket: str
    s3_prefix: str
    s3_access_key: str
    s3_secure: bool
    encrypt_archives: bool
    retain_backups_count: int
    retention_enabled: bool
    retention_complaints_years: int
    retention_foia_years: int
    retention_audit_years: int
    last_offsite_backup_at: str | None
    last_offsite_key: str
    last_retention_run_at: str | None
    last_backup_warning: str = LEFT_OUT
    has_s3_secret: bool
    has_archive_password: bool
    last_offsite_error: str = LEFT_OUT
    last_offsite_error_at: str = LEFT_OUT


class BackupSnapshotOut(Answer):
    object_key: str
    size_bytes: int
    last_modified: str


class BackupPolicyPageOut(Answer):
    policy: BackupPolicyOut
    snapshots: list[BackupSnapshotOut]


class SavedBackupPolicyOut(Answer):
    policy: BackupPolicyOut


class OffsiteRunOut(Answer):
    ran: bool
    object_key: str
    size_bytes: int
    pruned_snapshots: int
    warning: str


class RetentionRunOut(Answer):
    ran: bool
    audit_pruned: int
    foia_pruned: int
    complaints_pruned: int


class BackupCheckOut(Answer):
    id: str
    label: str
    done: bool
    route: str
    problem: str = LEFT_OUT


class ReadinessOut(Answer):
    checks: list[BackupCheckOut]
    counts: dict[str, int]


class StoredObjectOut(Answer):
    key: str
    size_bytes: int
    last_modified: str
    module: str
    status: ObjectStatus
    references: list[str]


class StorageSummaryOut(Answer):
    total_count: int
    total_bytes: int
    referenced_count: int
    referenced_bytes: int
    orphaned_count: int
    orphaned_bytes: int
    recent_count: int
    recent_bytes: int
    grace_hours: int


class WaitingRemovalOut(Answer):
    key: str
    queued_at: str
    attempts: int
    last_error: str


class StorageListingOut(Answer):
    summary: StorageSummaryOut
    items: list[StoredObjectOut]
    waiting_removals: list[WaitingRemovalOut]


class StorageObjectOut(Answer):
    deleted: bool
    key: str
    was_referenced: bool


class PurgeResultOut(Answer):
    deleted_count: int
    freed_bytes: int
    failed_count: int


class SamplesAddedOut(Answer):
    """How many of each kind of sample were added."""

    seeded: dict[str, int]
