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
  last_offsite_error?: string;
  last_offsite_error_at?: string;
  last_backup_warning?: string;
}

export type SetPolicy = (update: (prev: BackupPolicy) => BackupPolicy) => void;

export interface Snapshot {
  object_key: string;
  size_bytes?: number;
  last_modified?: string;
}

/** The forms that show their own errors. */
export type BackupForm = 'reminder' | 'restore' | 'offsite' | 'retention';

export type FormErrors = Partial<Record<BackupForm, unknown>>;

export type SetFormError = (form: BackupForm, error: unknown) => void;

export interface Readiness {
  checks?: { id: string; label: string; done: boolean; route: string }[];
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
}

export interface StorageItem {
  key: string;
  module: string;
  size_bytes: number;
  last_modified: string | null;
  status: string;
  references?: string[];
}
