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

import React from 'react';
import { formatDate } from '../../core/api.js';

/** Failures and warnings that show on every tab. */
export default function BackupAlerts({ policy, offsiteError, policyError, loadPolicy }) {
  const activeOffsiteError = offsiteError || policy.last_offsite_error;
  return (
    <>
      {activeOffsiteError && (
        <div
          role="alert"
          style={{
            marginBottom: '.85rem',
            padding: '.75rem 1rem',
            borderRadius: '8px',
            border: '1px solid var(--cd-red-600)',
            background: 'var(--cd-red-50)',
            color: 'var(--cd-red-800)',
            fontSize: '.9rem',
          }}
        >
          <strong>Offsite Backup Failed:</strong> {activeOffsiteError}
          {policy.last_offsite_error_at && !offsiteError && (
            <span style={{ display: 'block', fontSize: '.78rem', marginTop: '.2rem', opacity: 0.85 }}>
              Recorded at {formatDate(policy.last_offsite_error_at)}
            </span>
          )}
        </div>
      )}
      {policy.last_backup_warning && (
        <div className="error-msg" role="alert" style={{ marginBottom: '.85rem' }}>
          <strong>The latest backup may not restore fully:</strong> {policy.last_backup_warning}
        </div>
      )}
      {policyError && (
        <div className="error-msg" role="alert" style={{ marginBottom: '.85rem' }}>
          The backup and retention settings could not be loaded, so they cannot be changed yet. {policyError}{' '}
          <button type="button" className="btn sm" onClick={loadPolicy}>Try again</button>
        </div>
      )}
    </>
  );
}
