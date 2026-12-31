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

import { useState } from 'react';
import CsvLink from '../../../core/CsvLink.jsx';
import LoadError from '../../../core/LoadError.jsx';
import LoadingSkeleton from '../../../core/LoadingSkeleton.jsx';
import EmptyState from '../../../core/EmptyState.jsx';
import { ledgerSummary } from './ledgerSummary.js';
import LedgerSettings from './LedgerSettings.jsx';
import LedgerTable from './LedgerTable.jsx';
import { DEFAULT_LEDGER_CFG } from './constants.js';
import type { LedgerConfig } from './constants.js';
import { api } from '../../../core/api.js';
import { todayIso } from '../../../core/cityTime.js';
import { useAppForm } from '../../../core/form.js';
import { refresh } from '../../../core/loaded.js';
import { useToast } from '../../../core/toast.jsx';
import { useApi } from '../../../core/useApi.js';
import type { LedgerReportOut, LedgerSettingsOut } from '../../../core/apiTypes/index.js';

const DOLI = '/api/permits/reports/doli';

/** The settings the last loaded report came with, so that they stay while another period is on its way. */
function useLastConfig(loaded: LedgerConfig | undefined) {
  const [last, setLast] = useState({ loaded, config: { ...DEFAULT_LEDGER_CFG, ...loaded } });
  if (loaded && loaded !== last.loaded) setLast({ loaded, config: { ...DEFAULT_LEDGER_CFG, ...loaded } });
  return last.config;
}

export default function InspectorFeeReport() {
  const showToast = useToast();
  const currentYear = Number(todayIso().slice(0, 4));
  const [year, setYear] = useState(currentYear);
  const [quarter, setQuarter] = useState(0);
  const [showSettings, setShowSettings] = useState(false);
  const period = `year=${year}${quarter === 0 ? '' : `&quarter=${quarter}`}`;
  const { data, loading, error, reload } = useApi<LedgerReportOut>(`${DOLI}?${period}`);
  const report = error ? undefined : data;
  const config = useLastConfig(report?.config);
  const form = useAppForm({
    values: config,
    send: (values) => api<LedgerSettingsOut>(`${DOLI}/config`, { method: 'PUT', body: values }),
    done: async () => {
      showToast('Report configuration saved', 'ok');
      setShowSettings(false);
      await refresh(DOLI);
    },
  });
  return (
    <div className="card report-card">
      <div className="between card-heading">
        <div>
          <h2>Building Inspector Permit &amp; Fee Report</h2>
          <p className="muted">
            Quarterly or annual issued-permit ledger
            {ledgerSummary(config)}
          </p>
        </div>
        <div className="report-period">
          <label htmlFor="permit-report-year">Report Year</label>
          <select
            id="permit-report-year"
            value={year}
            onChange={(e) => setYear(Number(e.target.value))}
          >
            {Array.from({ length: 7 }, (_, i) => currentYear - 5 + i).map((yr) => (
              <option key={yr} value={yr}>{yr}</option>
            ))}
          </select>
          <label htmlFor="permit-report-period">Report Period</label>
          <select
            id="permit-report-period"
            value={quarter}
            onChange={(e) => setQuarter(Number(e.target.value))}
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
            aria-expanded={showSettings}
            onClick={() => setShowSettings((v) => !v)}
          >
            {showSettings ? 'Close Settings' : 'Configure'}
          </button>
          <CsvLink
            className="btn sm primary"
            href={`/api/permits/reports/doli.csv?${period}`}
          >
            Download CSV
          </CsvLink>
          <a
            className="btn sm"
            href={`/api/permits/reports/doli.pdf?${period}`}
            target="_blank"
            rel="noreferrer"
          >
            Export PDF
          <span className="sr-only"> (opens in new tab)</span></a>
        </div>
      </div>

      {showSettings && (
        <LedgerSettings form={form} />
      )}

      {loading ? (
        <LoadingSkeleton variant="table" label="Loading Building Inspector Permit & Fee report…" />
      ) : error ? (
        <LoadError message={error} onRetry={reload} />
      ) : !report || !report.rows.length ? (
        <EmptyState>No issued permits found for {report?.period_label || `${year}`}.</EmptyState>
      ) : (
        <LedgerTable doliData={report} cfg={config} />
      )}
    </div>
  );
}
