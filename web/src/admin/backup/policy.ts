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

import type { BackupPolicy } from './types.js';

const DEFAULTS = {
  enabled: false,
  schedule_frequency: 'daily',
  target_type: 'local_s3',
  s3_endpoint: '',
  s3_bucket: '',
  s3_prefix: 'backups/',
  s3_access_key: '',
  s3_secure: true,
  encrypt_archives: true,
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
export const DEFAULT_POLICY: BackupPolicy = DEFAULTS;

/** The counts of a form as the server takes them. */
export const withNumbers = <T extends object>(changes: T, counts: (keyof T)[]) => (
  Object.fromEntries(Object.entries(changes).map(([key, value]) => [key, counts.includes(key as keyof T) ? Number(value) : value]))
);
