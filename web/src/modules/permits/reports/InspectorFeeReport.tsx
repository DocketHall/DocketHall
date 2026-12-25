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

import LoadingSkeleton from '../../../core/LoadingSkeleton.jsx';
import EmptyState from '../../../core/EmptyState.jsx';
import { ledgerSummary } from './ledgerSummary.js';
import LedgerSettings from './LedgerSettings.jsx';
import LedgerTable from './LedgerTable.jsx';
import type { PermitReports } from './usePermitReports.js';

export default function InspectorFeeReport({ vm }: { vm: PermitReports }) {
  const { doliData, ledgerCfg, doliYear, setDoliYear, currentYear, doliQuarter, setDoliQuarter, showLedgerCfg, setShowLedgerCfg, editLedgerCfg, savingLedgerCfg, saveLedgerCfg, doliLoading, listErrors, loadDoli, ledgerCfgError } = vm;
  return (
    <div className="card report-card">
      <div className="between card-heading">
        <div>
          <h2>Building Inspector Permit &amp; Fee Report</h2>
          <p className="muted">
            Quarterly or annual issued-permit ledger
            {ledgerSummary(doliData?.config || ledgerCfg)}
          </p>
        </div>
        <div className="report-period">
          <label htmlFor="permit-report-year">Report Year</label>
          <select
            id="permit-report-year"
            value={doliYear}
            onChange={(e) => setDoliYear(Number(e.target.value))}
          >
            {Array.from({ length: 7 }, (_, i) => currentYear - 5 + i).map((yr) => (
              <option key={yr} value={yr}>{yr}</option>
            ))}
          </select>
          <label htmlFor="permit-report-period">Report Period</label>
          <select
            id="permit-report-period"
            value={doliQuarter}
            onChange={(e) => setDoliQuarter(e.target.value)}
          >
            <option value="0">Annual (Full Year)</option>
            <option value="1">Q1 (Jan–Mar)</option>
            <option value="2">Q2 (Apr–Jun)</option>
            <option value="3">Q3 (Jul–Sep)</option>
            <option value="4">Q4 (Oct–Dec)</option>
          </select>
          <button
            type="button"
            className="btn sm"
            aria-expanded={showLedgerCfg}
            onClick={() => setShowLedgerCfg((v) => !v)}
          >
            {showLedgerCfg ? 'Close Settings' : 'Configure'}
          </button>
          <a
            className="btn sm primary"
            href={`/api/permits/reports/doli.csv?year=${Number(doliYear)}${Number(doliQuarter) > 0 ? `&quarter=${Number(doliQuarter)}` : ''}`}
            download={`inspector-fee-report-${doliYear}-${Number(doliQuarter) > 0 ? `Q${doliQuarter}` : 'annual'}.csv`}
          >
            Download CSV
          </a>
          <a
            className="btn sm"
            href={`/api/permits/reports/doli.pdf?year=${Number(doliYear)}${Number(doliQuarter) > 0 ? `&quarter=${Number(doliQuarter)}` : ''}`}
            target="_blank"
            rel="noreferrer"
          >
            Export PDF
          <span className="sr-only"> (opens in new tab)</span></a>
        </div>
      </div>

      {showLedgerCfg && (
        <LedgerSettings ledgerCfg={ledgerCfg} editLedgerCfg={editLedgerCfg} savingLedgerCfg={savingLedgerCfg} saveLedgerCfg={saveLedgerCfg} ledgerCfgError={ledgerCfgError} />
      )}

      {doliLoading ? (
        <LoadingSkeleton variant="table" label="Loading Building Inspector Permit & Fee report…" />
      ) : listErrors.doli ? (
        <div className="error-msg" role="alert">
          {listErrors.doli} <button type="button" className="btn sm" onClick={() => loadDoli()}>Try Again</button>
        </div>
      ) : !doliData || !doliData.rows.length ? (
        <EmptyState>No issued permits found for {doliData?.period_label || `${doliYear}`}.</EmptyState>
      ) : (
        <LedgerTable doliData={doliData} ledgerCfg={ledgerCfg} />
      )}
    </div>
  );
}
