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

import type {
  BackupSnapshotOut,
  ReadinessOut,
  StorageSummaryOut,
  StoredObjectOut,
  WaitingRemovalOut,
} from '../../core/apiTypes/index.js';

/** The offsite and retention settings (`/api/backup/policy`), which share one record on the server. */
export interface BackupPolicy {
  enabled: boolean;
  schedule_frequency: string;
  target_type: string;
  s3_endpoint: string;
  s3_bucket: string;
  s3_prefix: string;
  s3_access_key: string;
  s3_secure: boolean;
  encrypt_archives: boolean;
  retain_backups_count: number;
  retention_enabled: boolean;
  retention_complaints_years: number;
  retention_foia_years: number;
  retention_audit_years: number;
  /** The passwords are never answered, only whether there is one. */
  has_s3_secret: boolean;
  has_archive_password: boolean;
  last_offsite_backup_at: string | null;
  last_retention_run_at: string | null;
  last_offsite_key?: string;
  last_offsite_error?: string;
  last_offsite_error_at?: string;
  last_backup_warning?: string;
}

export type Snapshot = BackupSnapshotOut;

/** `/api/backup/readiness`. */
export type Readiness = ReadinessOut;

export type StorageSummary = StorageSummaryOut;

export type StorageItem = StoredObjectOut;

/** A file that could not be deleted with its record, and is being tried again. */
export type WaitingRemoval = WaitingRemovalOut;

/** `POST /api/backup/storage/purge-orphans` when only counting. */
