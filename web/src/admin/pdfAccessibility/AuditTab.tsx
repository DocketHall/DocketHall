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
import type { RowActions } from './AuditRow.jsx';
import type { Audit } from './useAudit.js';
import type { BulkSorting } from './useBulkTriage.js';
import type { Repairs } from './useRepair.js';

interface AuditTabProps extends RowActions {
  audit: Audit;
  bulk: BulkSorting;
  repairs: Repairs;
  onRescan: () => void;
}

export default function AuditTab({ audit, bulk, repairs, onRescan, ...rowActions }: AuditTabProps) {
  const { items, summary, loading, waitingForScan, error } = audit;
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
        <BusyButton className="btn sm" onClick={onRescan} busy={loading}>
          {loading ? 'Scanning…' : 'Rescan PDFs'}
        </BusyButton>
      </div>

      <RepairResult repairResult={repairs.result} setRepairResult={repairs.setResult} />

      {summary && <AuditSummary auditSummary={summary} />}

      <AuditFilters filters={audit.filters} setFilter={audit.setFilter} />

      {waitingForScan && (
        <p role="status" className="muted">
          Another scan is running, perhaps from a page that you closed. This one starts by itself when there is room.
        </p>
      )}
      {error && <LoadError what="Stored files" message={error} busy={loading} onRetry={onRescan} />}

      {!loading && !!summary?.total_available && summary.total_available > 0 && (
        <div className="between gap-below small-text" role="status">
          <span>
            Checked {summary.scanned} of {summary.total_available} stored PDFs. {items.length} match the filters.
          </span>
          {summary.has_more && (
            <button type="button" className="btn sm" onClick={audit.checkMore}>
              Check More PDFs
            </button>
          )}
        </div>
      )}

      <BulkTriage selected={bulk.selected} busy={bulk.busy} result={bulk.result} sort={bulk.sort} />
      {items.length > 0
        ? <AuditResults items={items} bulk={bulk} repairs={repairs} {...rowActions} />
        : !loading && !error && <p className="muted flush">{summary?.has_more ? 'No match in the PDFs checked so far.' : 'No stored PDFs match the current filter.'}</p>}
    </div>
  );
}
