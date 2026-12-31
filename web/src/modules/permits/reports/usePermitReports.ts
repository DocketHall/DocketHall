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
import { api } from '../../../core/api.js';
import { listOf, refresh, useSettled } from '../../../core/loaded.js';
import { useToast } from '../../../core/toast.jsx';
import { useApi } from '../../../core/useApi.js';
import { DEFAULT_LEDGER_CFG } from './constants.js';
import type { LedgerConfig } from './constants.js';
import { todayIso } from '../../../core/cityTime.js';
import type {
  AssessorReportOut,
  AssessorRowOut,
  InspectorReportOut,
  InspectorRowOut,
  LedgerReportOut,
  LedgerRowOut,
  LedgerSettingsOut,
  PermitReportSummaryOut,
} from '../../../core/apiTypes/index.js';

export type LedgerRowData = LedgerRowOut;

export type LedgerReport = LedgerReportOut;

export type AssessorRow = AssessorRowOut;

export type InspectionRow = InspectorRowOut;

export type ReportSummary = PermitReportSummaryOut;

export type PermitReports = ReturnType<typeof usePermitReports>;

/** The columns and rates of the inspector's report. What is typed stays when another period is loaded. */
function useLedgerConfig(loaded: LedgerReport['config'] | undefined) {
  const [held, setHeld] = useState({ config: DEFAULT_LEDGER_CFG, typed: false, from: undefined as typeof loaded });
  if (loaded && !held.typed && loaded !== held.from) setHeld({ config: { ...DEFAULT_LEDGER_CFG, ...loaded }, typed: false, from: loaded });
  return {
    ledgerCfg: held.config,
    editLedgerCfg: (change: (config: LedgerConfig) => LedgerConfig) => setHeld((now) => ({ ...now, config: change(now.config), typed: true })),
    // The report on screen is still from before the save, so it does not count as newer.
    keepSaved: (saved: LedgerSettingsOut) => setHeld({ config: { ...DEFAULT_LEDGER_CFG, ...saved }, typed: false, from: loaded }),
  };
}

export function usePermitReports() {
  const currentYear = Number(todayIso().slice(0, 4));
  const summary = useApi<PermitReportSummaryOut>('/api/permits/reports/summary', { fallback: 'The report could not be loaded.' });

  const [assessorDateField, setAssessorDateField] = useState('issued');
  const [assessorStart, setAssessorStart] = useState('');
  const [assessorEnd, setAssessorEnd] = useState('');
  const [assessorStatus, setAssessorStatus] = useState('all');
  const assessorQs = new URLSearchParams({
    date_field: assessorDateField,
    start_date: assessorStart,
    end_date: assessorEnd,
    status: assessorStatus,
  }).toString();
  const assessor = useApi<AssessorReportOut>(`/api/permits/reports/assessor?${assessorQs}`);

  const [inspFilter, setInspFilter] = useState('');
  const [inspStatus, setInspStatus] = useState('all');
  const [inspStart, setInspStart] = useState('');
  const [inspEnd, setInspEnd] = useState('');
  const inspectorQs = new URLSearchParams({
    inspector: useSettled(inspFilter.trim(), 200),
    status: inspStatus,
    start_date: inspStart,
    end_date: inspEnd,
  }).toString();
  const inspector = useApi<InspectorReportOut>(`/api/permits/reports/inspector?${inspectorQs}`);

  const [doliYear, setDoliYear] = useState(currentYear);
  const [doliQuarter, setDoliQuarter] = useState('0');
  const quarter = Number(doliQuarter) > 0 ? `&quarter=${Number(doliQuarter)}` : '';
  const doli = useApi<LedgerReportOut>(`/api/permits/reports/doli?year=${Number(doliYear)}${quarter}`);
  const doliData = doli.error ? undefined : doli.data;

  const { ledgerCfg, editLedgerCfg, keepSaved } = useLedgerConfig(doliData?.config);
  const [showLedgerCfg, setShowLedgerCfg] = useState(false);
  const [savingLedgerCfg, setSavingLedgerCfg] = useState(false);
  const showToast = useToast();
  const [ledgerCfgError, setLedgerCfgError] = useState<unknown>(null);
  const saveLedgerCfg = async (nextCfg: LedgerConfig = ledgerCfg) => {
    setLedgerCfgError(null);
    setSavingLedgerCfg(true);
    try {
      const saved = await api<LedgerSettingsOut>('/api/permits/reports/doli/config', {
        method: 'PUT',
        body: nextCfg,
      });
      keepSaved(saved);
      showToast('Report configuration saved', 'ok');
      setShowLedgerCfg(false);
      await refresh('/api/permits/reports/doli');
    } catch (err) {
      setLedgerCfgError(err);
    } finally {
      setSavingLedgerCfg(false);
    }
  };

  return {
    data: summary.data, loading: summary.loading, loadError: summary.error, load: summary.reload, showToast, currentYear,
    assessorQs, assessorDateField, setAssessorDateField, assessorStart, setAssessorStart, assessorEnd, setAssessorEnd, assessorStatus, setAssessorStatus,
    assessorRows: listOf(assessor.data?.rows), assessorTotalValue: Number(assessor.data?.total_project_value) || 0, assessorCut: Boolean(assessor.data?.cut_short),
    assessorLoading: assessor.loading, assessorError: assessor.error, loadAssessor: assessor.reload,
    inspectorQs, inspFilter, setInspFilter, inspStatus, setInspStatus, inspStart, setInspStart, inspEnd, setInspEnd,
    inspRows: listOf(inspector.data?.rows), inspCut: Boolean(inspector.data?.cut_short),
    inspLoading: inspector.loading, inspError: inspector.error, loadInspector: inspector.reload,
    doliYear, setDoliYear, doliQuarter, setDoliQuarter, doliData, doliLoading: doli.loading, doliError: doli.error, loadDoli: doli.reload,
    ledgerCfg, editLedgerCfg, showLedgerCfg, setShowLedgerCfg, savingLedgerCfg, saveLedgerCfg, ledgerCfgError,
  };
}
