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
import LoadError from '../../core/LoadError.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import AuditFilters from './AuditFilters.jsx';
import AuditResults from './AuditResults.jsx';
import AuditSummary from './AuditSummary.jsx';
import BulkTriage from './BulkTriage.jsx';
import RepairResult from './RepairResult.jsx';
import type { AuditView } from './useAuditActions.js';

export default function AuditTab(props: AuditView) {
  const { loadAudit, loadingAudit, waitingForScan, auditErr, auditSummary, auditItems } = props;
  return (
    <div className="card">
      <div className="between gap-below">
        <div>
          <h2 className="flush">Stored PDF Accessibility Audit</h2>
          <p className="muted subtitle">
            The files most likely to affect residents come first.
          </p>
          <p className="muted subtitle">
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

      {waitingForScan && (
        <p role="status" className="muted">
          Another scan is running, perhaps from a page that you closed. This one starts by itself when there is room.
        </p>
      )}
      {auditErr && <LoadError what="Stored files" message={auditErr} busy={loadingAudit} onRetry={() => loadAudit()} />}

      {!loadingAudit && !!auditSummary?.total_available && auditSummary.total_available > 0 && (
        <div className="between gap-below small-text" role="status">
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
