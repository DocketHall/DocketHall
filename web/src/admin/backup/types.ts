/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU Affero General Public License for more details.
 *
 * You should have received a copy of the GNU Affero General Public License
 * along with this program.  If not, see <https://www.gnu.org/licenses/>.
 */

/** The offsite and retention settings (`/api/backup/policy`). Counts are text while being typed. */
export interface BackupPolicy {
  enabled: boolean;
  schedule_frequency: string;
  target_type: string;
  s3_endpoint: string;
  s3_bucket: string;
  s3_prefix: string;
  s3_access_key: string;
  s3_secret_key: string;
  s3_secure: boolean;
  encrypt_archives: boolean;
  archive_password: string;
  archive_password_confirm: string;
  retain_backups_count: number | string;
  retention_enabled: boolean;
  retention_complaints_years: number | string;
  retention_foia_years: number | string;
  retention_audit_years: number | string;
  has_s3_secret: boolean;
  has_archive_password: boolean;
  last_offsite_backup_at: string | null;
  last_retention_run_at: string | null;
  last_offsite_key?: string;
  last_offsite_error?: string;
  last_offsite_error_at?: string;
  last_backup_warning?: string;
}

/** The policy as the server sends it: without the secrets, and with the counts as numbers. */
export interface SavedBackupPolicy
  extends Omit<BackupPolicy, 's3_secret_key' | 'archive_password' | 'archive_password_confirm'> {
  retain_backups_count: number;
  retention_complaints_years: number;
  retention_foia_years: number;
  retention_audit_years: number;
  last_offsite_key: string;
}

/** `GET /api/backup/policy`. */
export interface PolicyAnswer {
  policy: SavedBackupPolicy;
  snapshots: Snapshot[];
}

export type SetPolicy = (update: (prev: BackupPolicy) => BackupPolicy) => void;

export interface Snapshot {
  object_key: string;
  size_bytes: number;
  last_modified: string | null;
}

/** The forms that show their own errors. */
export type BackupForm = 'reminder' | 'restore' | 'offsite' | 'retention';

export type FormErrors = Partial<Record<BackupForm, unknown>>;

export type SetFormError = (form: BackupForm, error: unknown) => void;

/** `/api/backup/readiness`. */
export interface Readiness {
  checks: { id: string; label: string; done: boolean; problem?: string; route: string }[];
  counts: Record<string, number>;
}

export interface StorageSummary {
  total_count: number;
  total_bytes: number;
  referenced_count: number;
  referenced_bytes: number;
  orphaned_count: number;
  orphaned_bytes: number;
  recent_count: number;
  recent_bytes: number;
  grace_hours: number;
}

export interface StorageItem {
  key: string;
  module: string;
  size_bytes: number;
  last_modified: string | null;
  status: 'orphaned' | 'recent' | 'referenced';
  references: string[];
}

/** `GET /api/backup/storage`. */
export interface StorageListing {
  summary: StorageSummary;
  items: StorageItem[];
  waiting_removals?: WaitingRemoval[];
}

/** A file that could not be deleted with its record, and is being tried again. */
export interface WaitingRemoval {
  key: string;
  queued_at: string;
  attempts: number;
  last_error: string;
}

/** `POST /api/backup/storage/purge-orphans` when only counting. */
export interface PurgePreview {
  dry_run: true;
  count: number;
  total_bytes: number;
  keys: string[];
}

/** The same when deleting. */
export interface PurgeResult {
  dry_run: false;
  deleted_count: number;
  freed_bytes: number;
  failed_count: number;
}

/** `POST /api/backup/run-offsite`. */
export interface OffsiteRun {
  ran: true;
  object_key: string;
  size_bytes: number;
  pruned_snapshots: number;
  warning: string;
}

/** `POST /api/backup/run-retention`. */
export interface RetentionRun {
  ran: true;
  complaints_pruned: number;
  foia_pruned: number;
  audit_pruned: number;
}

/** `POST /api/backup/import`. */
export interface RestoreResult {
  status: 'restored';
  restored_by: string;
  includes_users: boolean;
  row_counts: Record<string, number>;
  restored_files: number;
  /** Passwords, keys and two-factor settings the archive did not hold and this server did not have. */
  must_reenter?: string[];
  warnings?: string[];
}
