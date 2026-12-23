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
import BusyButton from '../BusyButton.jsx';
import AuditFilters from './AuditFilters.jsx';
import AuditResults from './AuditResults.jsx';
import AuditSummary from './AuditSummary.jsx';

export default function AuditTab(props) {
  const { loadAudit, loadingAudit, auditErr, auditSummary, auditItems } = props;
  return (
    <div className="card">
      <div className="between u-gap-0p75rem u-flex-wrap-wrap u-margin-bottom-0p75rem">
        <div>
          <h2 className="u-margin-0">Stored PDF Accessibility Audit</h2>
          <p className="muted u-margin-0p2rem-0-0 u-font-size-0p86rem">
            Sorted by risk priority (active, resident-facing, missing/stale companion, compliance score).
          </p>
        </div>
        <BusyButton className="btn sm" onClick={() => loadAudit()} busy={loadingAudit}>
          {loadingAudit ? 'Scanning…' : 'Rescan PDFs'}
        </BusyButton>
      </div>


      {auditSummary && <AuditSummary auditSummary={auditSummary} />}

      <AuditFilters {...props} />

      {auditErr && <div role="alert" className="u-color-red-800 u-margin-bottom-0p75rem">{auditErr}</div>}

      {!loadingAudit && auditSummary?.total_available > 0 && (
        <div className="between u-margin-bottom-0p75rem u-gap-0p5rem u-flex-wrap-wrap u-font-size-0p86rem" role="status">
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

      <AuditResults {...props} />
    </div>
  );
}
