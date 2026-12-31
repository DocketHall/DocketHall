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

import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../../../core/api.js';
import { useToast } from '../../../core/toast.jsx';
import { useLoad } from '../../../core/useLoad.js';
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

export function usePermitReports() {
  const currentYear = Number(todayIso().slice(0, 4));
  const [data, setData] = useState<ReportSummary | null>(null);
  const [doliYear, setDoliYear] = useState(currentYear);
  const [doliQuarter, setDoliQuarter] = useState('0');
  const [doliData, setDoliData] = useState<LedgerReport | null>(null);
  const [doliLoading, setDoliLoading] = useState(false);
  const [ledgerCfg, setLedgerCfg] = useState(DEFAULT_LEDGER_CFG);
  const [assessorDateField, setAssessorDateField] = useState('issued');
  const [assessorStart, setAssessorStart] = useState('');
  const [assessorEnd, setAssessorEnd] = useState('');
  const [assessorStatus, setAssessorStatus] = useState('all');
  const [assessorRows, setAssessorRows] = useState<AssessorRow[]>([]);
  const [assessorTotalValue, setAssessorTotalValue] = useState(0);
  const [assessorCut, setAssessorCut] = useState(false);
  const [assessorLoading, setAssessorLoading] = useState(false);
  const [listErrors, setListErrors] = useState({ assessor: '', inspector: '', doli: '' });
  const seqRef = useRef({ assessor: 0, inspector: 0, doli: 0 }); // a slow older answer never replaces a newer one
  const [inspFilter, setInspFilter] = useState('');
  const [inspStatus, setInspStatus] = useState('all');
  const [inspStart, setInspStart] = useState('');
  const [inspEnd, setInspEnd] = useState('');
  const [inspRows, setInspRows] = useState<InspectionRow[]>([]);
  const [inspCut, setInspCut] = useState(false);
  const [inspLoading, setInspLoading] = useState(false);

  const assessorQs = new URLSearchParams({
    date_field: assessorDateField,
    start_date: assessorStart,
    end_date: assessorEnd,
    status: assessorStatus,
  }).toString();

  const inspectorQs = new URLSearchParams({
    inspector: inspFilter,
    status: inspStatus,
    start_date: inspStart,
    end_date: inspEnd,
  }).toString();

  const loadAssessor = useCallback(async () => {
    const seq = ++seqRef.current.assessor;
    setAssessorLoading(true);
    try {
      const res = await api<AssessorReportOut>(`/api/permits/reports/assessor?${assessorQs}`);
      if (seq !== seqRef.current.assessor) return;
      setAssessorRows(Array.isArray(res?.rows) ? res.rows : []);
      setAssessorTotalValue(Number(res?.total_project_value) || 0);
      setAssessorCut(Boolean(res?.cut_short));
      setListErrors((prev) => ({ ...prev, assessor: '' }));
    } catch (err) {
      if (seq !== seqRef.current.assessor) return;
      setAssessorRows([]);
      setAssessorTotalValue(0);
      setListErrors((prev) => ({ ...prev, assessor: (err as Error).message }));
    } finally {
      if (seq === seqRef.current.assessor) setAssessorLoading(false);
    }
  }, [assessorQs]);

  const loadInspector = useCallback(async () => {
    const seq = ++seqRef.current.inspector;
    setInspLoading(true);
    try {
      const res = await api<InspectorReportOut>(`/api/permits/reports/inspector?${inspectorQs}`);
      if (seq !== seqRef.current.inspector) return;
      setInspRows(Array.isArray(res?.rows) ? res.rows : []);
      setInspCut(Boolean(res?.cut_short));
      setListErrors((prev) => ({ ...prev, inspector: '' }));
    } catch (err) {
      if (seq !== seqRef.current.inspector) return;
      setInspRows([]);
      setListErrors((prev) => ({ ...prev, inspector: (err as Error).message }));
    } finally {
      if (seq === seqRef.current.inspector) setInspLoading(false);
    }
  }, [inspectorQs]);

  useEffect(() => {
    void loadAssessor();
  }, [loadAssessor]);

  useEffect(() => {
    void loadInspector();
  }, [loadInspector]);
  const ledgerCfgEditedRef = useRef(false);
  const [showLedgerCfg, setShowLedgerCfg] = useState(false);
  const [savingLedgerCfg, setSavingLedgerCfg] = useState(false);
  const showToast = useToast();

  const editLedgerCfg = (change: (config: LedgerConfig) => LedgerConfig) => {
    ledgerCfgEditedRef.current = true;
    setLedgerCfg(change);
  };

  const loadDoli = useCallback(async (yr = doliYear, qtr = doliQuarter) => {
    const seq = ++seqRef.current.doli;
    setDoliLoading(true);
    try {
      const qParam = Number(qtr) > 0 ? `&quarter=${Number(qtr)}` : '';
      const res = await api<LedgerReportOut>(`/api/permits/reports/doli?year=${Number(yr)}${qParam}`);
      if (seq !== seqRef.current.doli) return;
      setDoliData(res);
      setListErrors((prev) => ({ ...prev, doli: '' }));
      // Changing the period reloads the ledger; settings being edited stay as typed.
      if (res?.config && !ledgerCfgEditedRef.current) setLedgerCfg({ ...DEFAULT_LEDGER_CFG, ...res.config });
    } catch (err) {
      if (seq !== seqRef.current.doli) return;
      setDoliData(null);
      setListErrors((prev) => ({ ...prev, doli: (err as Error).message }));
    } finally {
      if (seq === seqRef.current.doli) setDoliLoading(false);
    }
  }, [doliYear, doliQuarter]);

  const [ledgerCfgError, setLedgerCfgError] = useState<unknown>(null);
  const saveLedgerCfg = async (nextCfg: LedgerConfig = ledgerCfg) => {
    setLedgerCfgError(null);
    setSavingLedgerCfg(true);
    try {
      const saved = await api<LedgerSettingsOut>('/api/permits/reports/doli/config', {
        method: 'PUT',
        body: nextCfg,
      });
      ledgerCfgEditedRef.current = false;
      setLedgerCfg({ ...DEFAULT_LEDGER_CFG, ...saved });
      showToast('Report configuration saved', 'ok');
      setShowLedgerCfg(false);
      await loadDoli(doliYear, doliQuarter);
    } catch (err) {
      setLedgerCfgError(err);
    } finally {
      setSavingLedgerCfg(false);
    }
  };

  const fetchReport = useCallback(async () => {
    setData(await api<PermitReportSummaryOut>('/api/permits/reports/summary'));
  }, []);
  const { loading, loadError, reload: load } = useLoad(fetchReport, 'The report could not be loaded.');
  useEffect(() => { void loadDoli(doliYear, doliQuarter); }, [doliYear, doliQuarter, loadDoli]);

  return { ledgerCfgError, currentYear, seqRef, assessorQs, inspectorQs, loadAssessor, loadInspector, ledgerCfgEditedRef, showToast, editLedgerCfg, loadDoli, saveLedgerCfg, fetchReport, data, setData, doliYear, setDoliYear, doliQuarter, setDoliQuarter, doliData, setDoliData, doliLoading, setDoliLoading, ledgerCfg, setLedgerCfg, assessorDateField, setAssessorDateField, assessorStart, setAssessorStart, assessorEnd, setAssessorEnd, assessorStatus, setAssessorStatus, assessorRows, setAssessorRows, assessorTotalValue, setAssessorTotalValue, assessorCut, assessorLoading, setAssessorLoading, listErrors, setListErrors, inspFilter, setInspFilter, inspStatus, setInspStatus, inspStart, setInspStart, inspEnd, setInspEnd, inspRows, setInspRows, inspCut, inspLoading, setInspLoading, showLedgerCfg, setShowLedgerCfg, savingLedgerCfg, setSavingLedgerCfg, loading, loadError, load };
}
