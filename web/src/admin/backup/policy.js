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

export const OFFSITE_FIELDS = [
  'enabled', 'schedule_frequency', 'target_type', 's3_endpoint', 's3_bucket', 's3_prefix', 's3_access_key',
  's3_secret_key', 's3_secure', 'encrypt_archives', 'archive_password', 'retain_backups_count',
];
export const RETENTION_FIELDS = ['retention_enabled', 'retention_complaints_years', 'retention_foia_years', 'retention_audit_years'];
export const NUMBER_FIELDS = new Set([
  'retain_backups_count', 'retention_complaints_years', 'retention_foia_years', 'retention_audit_years',
]);

/**
 * @typedef {{ [key: string]: any, last_offsite_error?: string, last_offsite_error_at?: string,
 *   last_backup_warning?: string }} BackupPolicy
 */

/** @type {BackupPolicy} */
export const DEFAULT_POLICY = {
  enabled: false,
  schedule_frequency: 'daily',
  target_type: 'local_s3',
  s3_endpoint: '',
  s3_bucket: '',
  s3_prefix: 'backups/',
  s3_access_key: '',
  s3_secret_key: '',
  s3_secure: true,
  encrypt_archives: false,
  archive_password: '',
  // Typed twice, because nobody can open a backup made with a mistyped password. Never sent.
  archive_password_confirm: '',
  retain_backups_count: 30,
  retention_enabled: false,
  retention_complaints_years: 0,
  retention_foia_years: 0,
  retention_audit_years: 0,
  has_s3_secret: false,
  has_archive_password: false,
  last_offsite_backup_at: null,
  last_retention_run_at: null,
};
