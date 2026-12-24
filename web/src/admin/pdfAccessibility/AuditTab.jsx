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
import BusyButton from '../../core/BusyButton.jsx';
import AuditFilters from './AuditFilters.jsx';
import AuditResults from './AuditResults.jsx';
import AuditSummary from './AuditSummary.jsx';
import BulkTriage from './BulkTriage.jsx';
import RepairResult from './RepairResult.jsx';

export default function AuditTab(props) {
  const { loadAudit, loadingAudit, auditErr, auditSummary, auditItems } = props;
  return (
    <div className="card">
      <div className="between" style={{ gap: '.75rem', flexWrap: 'wrap', marginBottom: '.75rem' }}>
        <div>
          <h2 style={{ margin: 0 }}>Stored PDF Accessibility Audit</h2>
          <p className="muted" style={{ margin: '.2rem 0 0', fontSize: '.86rem' }}>
            The files most likely to affect residents come first.
          </p>
          <p className="muted" style={{ margin: '.2rem 0 0', fontSize: '.86rem' }}>
            Not listed: packets, minutes and code book PDFs that DocketHall makes itself, and notice files linked from other websites.
          </p>
        </div>
        <BusyButton className="btn sm" onClick={() => loadAudit()} busy={loadingAudit}>
          {loadingAudit ? 'Scanning…' : 'Rescan PDFs'}
        </BusyButton>
      </div>

      <RepairResult {...props} />

      {auditSummary && <AuditSummary auditSummary={auditSummary} />}

      <AuditFilters {...props} />

      {auditErr && <div role="alert" style={{ color: 'var(--cd-red-800)', marginBottom: '.75rem' }}>{auditErr}</div>}

      {!loadingAudit && auditSummary?.total_available > 0 && (
        <div className="between" role="status" style={{ marginBottom: '.75rem', gap: '.5rem', flexWrap: 'wrap', fontSize: '.86rem' }}>
          <span>
            Checked {auditSummary.scanned} of {auditSummary.total_available} stored PDFs. {auditItems.length} match the filters.
          </span>
          {auditSummary.has_more && (
            <button type="button" className="btn sm" onClick={() => loadAudit(auditSummary.next_offset)}>
              Check More PDFs
            </button>
          )}
        </div>
      )}

      <BulkTriage {...props} />
      <AuditResults {...props} />
    </div>
  );
}
