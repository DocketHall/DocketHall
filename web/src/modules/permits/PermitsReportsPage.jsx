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

import React, { useCallback, useEffect, useRef, useState } from 'react';
import { api, formatDateOnly, formatMoney } from '../../core/api.js';
import DataTable from '../../core/DataTable.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import { formatStatusLabel } from '../../core/StatusBadge.jsx';
import { useToast } from '../../core/toast.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import { useKeepFocus } from '../records/shared/useKeepFocus.js';

const fmtMoney = (cents) =>
  `$${((Number(cents) || 0) / 100).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

const DEFAULT_LEDGER_CFG = {
  city_fee_split: 0.75,
  plan_check_split: 0.75,
  surcharge_rate: 0.0005,
  min_surcharge: 1.0,
  include_contractor_license: false,
  include_valuation: true,
  include_city_fee_split: true,
  include_plan_check: true,
  include_plan_check_split: true,
  include_surcharge: true,
  include_paid: true,
  include_date_finaled: true,
};

export default function PermitsReportsPage({ onNavigate }) {
  const keepRef = useKeepFocus();
  const currentYear = new Date().getFullYear();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [doliYear, setDoliYear] = useState(currentYear);
  const [doliQuarter, setDoliQuarter] = useState('0');
  const [doliData, setDoliData] = useState(null);
  const [doliLoading, setDoliLoading] = useState(false);
  const [ledgerCfg, setLedgerCfg] = useState(DEFAULT_LEDGER_CFG);
  const [assessorDateField, setAssessorDateField] = useState('issued');
  const [assessorStart, setAssessorStart] = useState('');
  const [assessorEnd, setAssessorEnd] = useState('');
  const [assessorStatus, setAssessorStatus] = useState('all');
  const [assessorRows, setAssessorRows] = useState([]);
  const [assessorTotalValue, setAssessorTotalValue] = useState(0);
  const [assessorLoading, setAssessorLoading] = useState(false);
  const [listErrors, setListErrors] = useState({ assessor: '', inspector: '', doli: '' });
  const seqRef = useRef({ assessor: 0, inspector: 0, doli: 0 }); // a slow older answer never replaces a newer one
  const [inspFilter, setInspFilter] = useState('');
  const [inspStatus, setInspStatus] = useState('all');
  const [inspStart, setInspStart] = useState('');
  const [inspEnd, setInspEnd] = useState('');
  const [inspRows, setInspRows] = useState([]);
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
      const res = await api(`/api/permits/reports/assessor?${assessorQs}`);
      if (seq !== seqRef.current.assessor) return;
      setAssessorRows(Array.isArray(res?.rows) ? res.rows : []);
      setAssessorTotalValue(Number(res?.total_project_value) || 0);
      setListErrors((prev) => ({ ...prev, assessor: '' }));
    } catch (err) {
      if (seq !== seqRef.current.assessor) return;
      setAssessorRows([]);
      setAssessorTotalValue(0);
      setListErrors((prev) => ({ ...prev, assessor: err.message }));
    } finally {
      if (seq === seqRef.current.assessor) setAssessorLoading(false);
    }
  }, [assessorQs]);

  const loadInspector = useCallback(async () => {
    const seq = ++seqRef.current.inspector;
    setInspLoading(true);
    try {
      const res = await api(`/api/permits/reports/inspector?${inspectorQs}`);
      if (seq !== seqRef.current.inspector) return;
      setInspRows(Array.isArray(res?.rows) ? res.rows : []);
      setListErrors((prev) => ({ ...prev, inspector: '' }));
    } catch (err) {
      if (seq !== seqRef.current.inspector) return;
      setInspRows([]);
      setListErrors((prev) => ({ ...prev, inspector: err.message }));
    } finally {
      if (seq === seqRef.current.inspector) setInspLoading(false);
    }
  }, [inspectorQs]);

  useEffect(() => {
    loadAssessor();
  }, [loadAssessor]);

  useEffect(() => {
    loadInspector();
  }, [loadInspector]);
  const ledgerCfgEditedRef = useRef(false);
  const [showLedgerCfg, setShowLedgerCfg] = useState(false);
  const [savingLedgerCfg, setSavingLedgerCfg] = useState(false);
  const showToast = useToast();

  const editLedgerCfg = (change) => {
    ledgerCfgEditedRef.current = true;
    setLedgerCfg(change);
  };

  const loadDoli = useCallback(async (yr = doliYear, qtr = doliQuarter) => {
    const seq = ++seqRef.current.doli;
    setDoliLoading(true);
    try {
      const qParam = Number(qtr) > 0 ? `&quarter=${Number(qtr)}` : '';
      const res = await api(`/api/permits/reports/doli?year=${Number(yr)}${qParam}`);
      if (seq !== seqRef.current.doli) return;
      setDoliData(res);
      setListErrors((prev) => ({ ...prev, doli: '' }));
      // Changing the period reloads the ledger; settings being edited stay as typed.
      if (res?.config && !ledgerCfgEditedRef.current) setLedgerCfg({ ...DEFAULT_LEDGER_CFG, ...res.config });
    } catch (err) {
      if (seq !== seqRef.current.doli) return;
      setDoliData(null);
      setListErrors((prev) => ({ ...prev, doli: err.message }));
    } finally {
      if (seq === seqRef.current.doli) setDoliLoading(false);
    }
  }, [doliYear, doliQuarter]);

  const saveLedgerCfg = async (nextCfg = ledgerCfg) => {
    setSavingLedgerCfg(true);
    try {
      const saved = await api('/api/permits/reports/doli/config', {
        method: 'PUT',
        body: nextCfg,
      });
      ledgerCfgEditedRef.current = false;
      setLedgerCfg({ ...DEFAULT_LEDGER_CFG, ...saved });
      showToast('Report configuration saved', 'ok');
      setShowLedgerCfg(false);
      await loadDoli(doliYear, doliQuarter);
    } catch (err) {
      showToast(err.message, 'error');
    } finally {
      setSavingLedgerCfg(false);
    }
  };

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setData(await api('/api/permits/reports/summary'));
      setLoadError('');
    } catch (err) {
      setLoadError(err.message || 'The report could not be loaded.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);
  useEffect(() => { loadDoli(doliYear, doliQuarter); }, [doliYear, doliQuarter, loadDoli]);

  if (loadError) {
    return (
      <section ref={keepRef} id="section-permits-reports">
        <div className="card error-msg" role="alert">
          {loadError} <BusyButton type="button" className="btn sm" onClick={load} busy={loading}>Try Again</BusyButton>
        </div>
      </section>
    );
  }

  if (loading || !data) {
    return (
      <section ref={keepRef} id="section-permits-reports">
        <div className="card"><LoadingSkeleton variant="table" label="Loading operational & revenue dashboard…" /></div>
      </section>
    );
  }

  const { permits: p, revenue: rv, inspections: ins, contractors: ct, compliance_programs: cp, code_enforcement: ce } = data;
  const maxMonth = Math.max(1, ...(p.by_month || []).map((m) => m.count));

  return (
    <section ref={keepRef} id="section-permits-reports">
      <div className="between" style={{ marginBottom: '1rem', flexWrap: 'wrap', gap: '.5rem' }}>
        <div>
          <h1 style={{ margin: 0 }}>Reports &amp; Revenue</h1>
          <p className="muted" style={{ margin: '.2rem 0 0' }}>
            Real-time metrics across Permitting, Fee &amp; Escrow Revenue, Inspections, Contractor Licensing, Recurring Compliance, and Code Enforcement.
          </p>
        </div>
        <div className="actions">
          <button type="button" className="btn sm" onClick={load}>Refresh</button>
          <button
            type="button"
            className="btn sm"
            onClick={async () => {
              try {
                const res = await api('/api/permits/reports/send-daily-digest', { method: 'POST' });
                showToast(res.sent ? 'Daily compliance digest sent to staff recipients' : 'No overdue/expiring items to report', 'ok');
              } catch (err) {
                showToast(err.message, 'error');
              }
            }}
          >
            Send Daily Digest Now
          </button>
          <a className="btn sm primary" href="/api/permits/reports/summary.csv" download="dockethall-operational-report.csv">
            Export Report CSV
          </a>
        </div>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(175px, 1fr))', gap: '.75rem', marginBottom: '1rem' }}>
        <div className="card" style={{ margin: 0 }}>
          <div className="muted" style={{ fontSize: '.8rem' }}>Total Permits</div>
          <div style={{ fontSize: '1.6rem', fontWeight: 700 }}>{p.total}</div>
          <div className="muted" style={{ fontSize: '.78rem' }}>{p.open} open · {p.issued} issued/closed</div>
        </div>
        <div className="card" style={{ margin: 0 }}>
          <div className="muted" style={{ fontSize: '.8rem' }}>Avg. Review Turnaround</div>
          <div style={{ fontSize: '1.6rem', fontWeight: 700 }}>{p.avg_turnaround_days != null ? `${p.avg_turnaround_days}d` : '—'}</div>
          <div className="muted" style={{ fontSize: '.78rem' }}>Est. Value: ${Number(p.total_estimated_value || 0).toLocaleString()}</div>
        </div>
        <div className="card" style={{ margin: 0 }}>
          <div className="muted" style={{ fontSize: '.8rem' }}>Fees Collected</div>
          <div style={{ fontSize: '1.6rem', fontWeight: 700, color: '#15803d' }}>{fmtMoney(rv.payments_cents)}</div>
          <div className="muted" style={{ fontSize: '.78rem' }}>Assessed: {fmtMoney(rv.fees_assessed_cents)}</div>
        </div>
        <div className="card" style={{ margin: 0 }}>
          <div className="muted" style={{ fontSize: '.8rem' }}>Outstanding Balance</div>
          <div style={{ fontSize: '1.6rem', fontWeight: 700, color: rv.balance_due_cents > 0 ? '#b45309' : undefined }}>
            {fmtMoney(rv.balance_due_cents)}
          </div>
          <div className="muted" style={{ fontSize: '.78rem' }}>Escrow Held: {fmtMoney(rv.escrow_held_cents)}</div>
        </div>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 300px), 1fr))', gap: '1rem', marginBottom: '1rem' }}>
        <div className="card" style={{ margin: 0 }}>
          <h2 style={{ marginTop: 0 }}>Monthly Permit Volume</h2>
          {!(p.by_month || []).length ? (
            <EmptyState>No permit applications recorded yet.</EmptyState>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '.45rem' }}>
              {p.by_month.map((m) => (
                <div key={m.month} style={{ display: 'flex', alignItems: 'center', gap: '.6rem', fontSize: '.85rem' }}>
                  <span style={{ width: 70, fontVariantNumeric: 'tabular-nums' }}>{m.month}</span>
                  <div style={{ flex: 1, background: '#f1f5f9', borderRadius: 4, height: 18, overflow: 'hidden' }}>
                    <div
                      style={{
                        width: `${Math.max(6, Math.round((m.count / maxMonth) * 100))}%`,
                        background: '#2563eb',
                        height: '100%',
                      }}
                    />
                  </div>
                  <strong style={{ width: 28, textAlign: 'right' }}>{m.count}</strong>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="card" style={{ margin: 0 }}>
          <h2 style={{ marginTop: 0 }}>Permits by Type</h2>
          {!(p.by_type || []).length ? (
            <EmptyState>No permits recorded yet.</EmptyState>
          ) : (
            <div role="region" tabIndex={0} aria-label="Permits by Type" style={{ overflowX: 'auto' }}>
            <DataTable aria-label="Permits by Type">
              <thead><tr><th scope="col">Permit Type</th><th scope="col" style={{ textAlign: 'right' }}>Count</th></tr></thead>
              <tbody>
                {p.by_type.map((t) => (
                  <tr key={t.type}><td>{t.type}</td><td style={{ textAlign: 'right', fontWeight: 600 }}>{t.count}</td></tr>
                ))}
              </tbody>
            </DataTable>
            </div>
          )}
        </div>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(230px, 1fr))', gap: '1rem' }}>
        <div className="card" style={{ margin: 0 }}>
          <h2 style={{ marginTop: 0, fontSize: '1.17em' }}>Inspections</h2>
          <div style={{ fontSize: '.9rem', lineHeight: 1.7 }}>
            <div>Scheduled: <strong>{ins.scheduled}</strong></div>
            <div>Passed: <strong style={{ color: '#15803d' }}>{ins.passed}</strong></div>
            <div>Failed / Partial: <strong style={{ color: '#b91c1c' }}>{ins.failed + ins.partial}</strong></div>
          </div>
          <button type="button" className="btn sm" style={{ marginTop: '.5rem' }} onClick={() => onNavigate('#permits-review')}>
            Open Review Queue
          </button>
        </div>

        <div className="card" style={{ margin: 0 }}>
          <h2 style={{ marginTop: 0, fontSize: '1.17em' }}>Contractor Licensing</h2>
          <div style={{ fontSize: '.9rem', lineHeight: 1.7 }}>
            <div>Compliant: <strong style={{ color: '#15803d' }}>{ct.compliant}</strong></div>
            <div>Blocked / Expired: <strong style={{ color: '#b91c1c' }}>{ct.blocked}</strong></div>
            <div>Expiring &le; 30d: <strong>{ct.expiring_soon}</strong></div>
          </div>
          <button type="button" className="btn sm" style={{ marginTop: '.5rem' }} onClick={() => onNavigate('#contractors')}>
            Manage Contractors
          </button>
        </div>

        <div className="card" style={{ margin: 0 }}>
          <h2 style={{ marginTop: 0, fontSize: '1.17em' }}>Rental &amp; Fire Compliance</h2>
          <div style={{ fontSize: '.9rem', lineHeight: 1.7 }}>
            <div>On Schedule: <strong style={{ color: '#15803d' }}>{cp.ok}</strong></div>
            <div>Due &le; 30d: <strong style={{ color: '#b45309' }}>{cp.due_soon}</strong></div>
            <div>Overdue: <strong style={{ color: '#b91c1c' }}>{cp.overdue}</strong></div>
          </div>
          <button type="button" className="btn sm" style={{ marginTop: '.5rem' }} onClick={() => onNavigate('#compliance-programs')}>
            View Compliance Programs
          </button>
        </div>

        <div className="card" style={{ margin: 0 }}>
          <h2 style={{ marginTop: 0, fontSize: '1.17em' }}>Code Enforcement</h2>
          <div style={{ fontSize: '.9rem', lineHeight: 1.7 }}>
            <div>Total Cases: <strong>{ce.total}</strong></div>
            <div>Open Cases: <strong>{ce.open}</strong></div>
            <div>Overdue Deadlines: <strong style={{ color: '#b91c1c' }}>{ce.overdue}</strong></div>
          </div>
          <button type="button" className="btn sm" style={{ marginTop: '.5rem' }} onClick={() => onNavigate('#complaints-manage')}>
            Open Code Enforcement
          </button>
        </div>
      </div>

      <div className="card" style={{ marginTop: '1rem' }}>
        <div className="between" style={{ marginBottom: '.75rem', flexWrap: 'wrap', gap: '.5rem' }}>
          <div>
            <h2 style={{ margin: 0 }}>Building Inspector Permit &amp; Fee Report</h2>
            <p className="muted" style={{ margin: '.2rem 0 0', fontSize: '.85rem' }}>
              Quarterly or annual issued-permit ledger
              {(() => {
                const activeCfg = doliData?.config || ledgerCfg;
                const parts = [];
                if (activeCfg.include_valuation) parts.push('valuation');
                parts.push(activeCfg.include_city_fee_split ? `city fee (${Number((activeCfg.city_fee_split * 100).toFixed(2))}% split)` : 'city fee');
                if (activeCfg.include_plan_check) {
                  parts.push(activeCfg.include_plan_check_split ? `plan check (${Number((activeCfg.plan_check_split * 100).toFixed(2))}% split)` : 'plan check');
                }
                if (activeCfg.include_surcharge) parts.push(`state surcharge (${activeCfg.surcharge_rate}, min $${Number(activeCfg.min_surcharge ?? 1).toFixed(2)})`);
                if (activeCfg.include_paid) parts.push('paid status');
                if (activeCfg.include_date_finaled) parts.push('date finaled');
                return parts.length ? ` with ${parts.join(', ')}.` : '.';
              })()}
            </p>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '.5rem', flexWrap: 'wrap' }}>
            <select
              aria-label="Report Year"
              value={doliYear}
              onChange={(e) => setDoliYear(Number(e.target.value))}
              style={{ width: 'auto', margin: 0 }}
            >
              {Array.from({ length: 7 }, (_, i) => currentYear - 5 + i).map((yr) => (
                <option key={yr} value={yr}>{yr}</option>
              ))}
            </select>
            <select
              aria-label="Report Period"
              value={doliQuarter}
              onChange={(e) => setDoliQuarter(e.target.value)}
              style={{ width: 'auto', margin: 0 }}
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
          <div style={{ background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: 8, padding: '.85rem', marginBottom: '.85rem' }}>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))', gap: '.75rem', marginBottom: '.75rem' }}>
              <label style={{ fontSize: '.84rem', display: 'flex', flexDirection: 'column', gap: '.25rem' }}>
                <span>City Fee Split (0–1)</span>
                <input
                  type="number"
                  step="0.01"
                  min="0"
                  max="1"
                  value={ledgerCfg.city_fee_split}
                  onChange={(e) => editLedgerCfg((c) => ({ ...c, city_fee_split: Number(e.target.value) }))}
                />
              </label>
              <label style={{ fontSize: '.84rem', display: 'flex', flexDirection: 'column', gap: '.25rem' }}>
                <span>Plan Check Split (0–1)</span>
                <input
                  type="number"
                  step="0.01"
                  min="0"
                  max="1"
                  value={ledgerCfg.plan_check_split}
                  onChange={(e) => editLedgerCfg((c) => ({ ...c, plan_check_split: Number(e.target.value) }))}
                />
              </label>
              <label style={{ fontSize: '.84rem', display: 'flex', flexDirection: 'column', gap: '.25rem' }}>
                <span>Default Surcharge Rate</span>
                <input
                  type="number"
                  step="0.0001"
                  min="0"
                  max="0.1"
                  value={ledgerCfg.surcharge_rate}
                  onChange={(e) => editLedgerCfg((c) => ({ ...c, surcharge_rate: Number(e.target.value) }))}
                />
              </label>
              <label style={{ fontSize: '.84rem', display: 'flex', flexDirection: 'column', gap: '.25rem' }}>
                <span>Minimum Surcharge ($)</span>
                <input
                  type="number"
                  step="0.25"
                  min="0"
                  max="500"
                  value={ledgerCfg.min_surcharge ?? 1}
                  onChange={(e) => editLedgerCfg((c) => ({ ...c, min_surcharge: Number(e.target.value) }))}
                />
              </label>
            </div>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '.9rem', marginBottom: '.75rem', fontSize: '.84rem' }}>
              {[
                ['include_contractor_license', 'License #'],
                ['include_valuation', 'Valuation'],
                ['include_city_fee_split', 'City Fee Split'],
                ['include_plan_check', 'Plan Check'],
                ['include_plan_check_split', 'Plan Check Split'],
                ['include_surcharge', 'State Surcharge'],
                ['include_paid', 'Paid'],
                ['include_date_finaled', 'Date Finaled'],
              ].map(([key, label]) => (
                <label key={key} style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem', cursor: 'pointer' }}>
                  <input
                    type="checkbox"
                    checked={Boolean(ledgerCfg[key])}
                    onChange={(e) => editLedgerCfg((c) => ({ ...c, [key]: e.target.checked }))}
                  />
                  <span>{label}</span>
                </label>
              ))}
            </div>
            <div className="actions">
              <BusyButton
                type="button"
                className="btn sm primary"
                busy={savingLedgerCfg}
                onClick={() => saveLedgerCfg(ledgerCfg)}
              >
                {savingLedgerCfg ? 'Saving…' : 'Save Configuration'}
              </BusyButton>
              <BusyButton
                type="button"
                className="btn sm"
                busy={savingLedgerCfg}
                onClick={() => saveLedgerCfg(DEFAULT_LEDGER_CFG)}
              >
                Reset Defaults
              </BusyButton>
            </div>
          </div>
        )}

        {doliLoading ? (
          <LoadingSkeleton variant="table" label="Loading Building Inspector Permit & Fee report…" />
        ) : listErrors.doli ? (
          <div className="error-msg" role="alert">
            {listErrors.doli} <button type="button" className="btn sm" onClick={() => loadDoli()}>Try Again</button>
          </div>
        ) : !doliData || !doliData.rows.length ? (
          <EmptyState>No issued permits found for {doliData?.period_label || `${doliYear}`}.</EmptyState>
        ) : (() => {
          const cfg = doliData.config || ledgerCfg;
          const leadCols = cfg.include_contractor_license ? 6 : 5;
          const totalCols = leadCols
            + (cfg.include_valuation ? 1 : 0)
            + 1
            + (cfg.include_city_fee_split ? 1 : 0)
            + (cfg.include_plan_check ? 1 + (cfg.include_plan_check_split ? 1 : 0) : 0)
            + (cfg.include_surcharge ? 1 : 0)
            + (cfg.include_paid ? 1 : 0)
            + (cfg.include_date_finaled ? 1 : 0);
          return (
          <div role="region" aria-label="Building Inspector Permit and Fee Report" tabIndex={0} style={{ overflowX: 'auto' }}>
            <DataTable aria-label="Building Inspector Permit and Fee Report" className="table" style={{ width: '100%', fontSize: '.84rem' }}>
              <thead>
                <tr>
                  <th scope="col">Permit #</th>
                  <th scope="col">Permit Type</th>
                  <th scope="col">Name</th>
                  {cfg.include_contractor_license && <th scope="col">License #</th>}
                  <th scope="col">Project Address</th>
                  <th scope="col">Date Issued</th>
                  {cfg.include_valuation && <th scope="col" style={{ textAlign: 'right' }}>Valuation</th>}
                  <th scope="col" style={{ textAlign: 'right' }}>City Fee</th>
                  {cfg.include_city_fee_split && <th scope="col" style={{ textAlign: 'right' }}>{Number((cfg.city_fee_split * 100).toFixed(2))}%</th>}
                  {cfg.include_plan_check && <th scope="col" style={{ textAlign: 'right' }}>Plan Ck.</th>}
                  {cfg.include_plan_check && cfg.include_plan_check_split && <th scope="col" style={{ textAlign: 'right' }}>{Number((cfg.plan_check_split * 100).toFixed(2))}%</th>}
                  {cfg.include_surcharge && <th scope="col" style={{ textAlign: 'right' }}>Surcharge</th>}
                  {cfg.include_paid && <th scope="col" style={{ textAlign: 'center' }}>Paid</th>}
                  {cfg.include_date_finaled && <th scope="col">Date Finaled</th>}
                </tr>
              </thead>
              <tbody>
                {doliData.rows.map((r) => (
                  <tr key={r.permit_number}>
                    <td><code>{r.permit_number}</code></td>
                    <td>{r.permit_type}</td>
                    <td>{r.name}</td>
                    {cfg.include_contractor_license && <td>{r.contractor_license || '—'}</td>}
                    <td>{r.project_address}</td>
                    <td>{formatDateOnly(r.date_issued, '—')}</td>
                    {cfg.include_valuation && <td style={{ textAlign: 'right' }}>{r.valuation > 0 ? `${formatMoney(r.valuation)}` : 'N/A'}</td>}
                    <td style={{ textAlign: 'right' }}>{formatMoney(r.city_fee)}</td>
                    {cfg.include_city_fee_split && <td style={{ textAlign: 'right' }}>{formatMoney(r.city_fee_75)}</td>}
                    {cfg.include_plan_check && <td style={{ textAlign: 'right' }}>{formatMoney(r.plan_check_fee)}</td>}
                    {cfg.include_plan_check && cfg.include_plan_check_split && <td style={{ textAlign: 'right' }}>{formatMoney(r.plan_check_fee_75)}</td>}
                    {cfg.include_surcharge && <td style={{ textAlign: 'right' }}>{formatMoney(r.surcharge)}</td>}
                    {cfg.include_paid && <td style={{ textAlign: 'center' }}>{r.paid_mark}</td>}
                    {cfg.include_date_finaled && <td>{formatDateOnly(r.date_finaled, '')}</td>}
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr style={{ fontWeight: 700, background: '#f8fafc' }}>
                  <td colSpan={leadCols}>Totals ({doliData.rows.length} permits · {doliData.period_label})</td>
                  {cfg.include_valuation && <td style={{ textAlign: 'right' }}>{formatMoney(doliData.totals.valuation)}</td>}
                  <td style={{ textAlign: 'right' }}>{formatMoney(doliData.totals.city_fee)}</td>
                  {cfg.include_city_fee_split && <td style={{ textAlign: 'right' }}>{formatMoney(doliData.totals.city_fee_75)}</td>}
                  {cfg.include_plan_check && <td style={{ textAlign: 'right' }}>{formatMoney(doliData.totals.plan_check_fee)}</td>}
                  {cfg.include_plan_check && cfg.include_plan_check_split && <td style={{ textAlign: 'right' }}>{formatMoney(doliData.totals.plan_check_fee_75)}</td>}
                  {cfg.include_surcharge && <td style={{ textAlign: 'right' }}>{formatMoney(doliData.totals.surcharge)}</td>}
                  {cfg.include_paid && <td style={{ textAlign: 'right' }}>{formatMoney(doliData.totals.paid)}</td>}
                  {cfg.include_date_finaled && <td />}
                </tr>
                <tr style={{ fontWeight: 700, background: '#eef2ff' }}>
                  <td colSpan={totalCols}>
                    Total Inspector Fees (City Fee Split + Plan Check Split): {formatMoney(doliData.totals.total_inspector_fees ?? ((doliData.totals.city_fee_75 || 0) + (doliData.totals.plan_check_fee_75 || 0)))}
                  </td>
                </tr>
              </tfoot>
            </DataTable>
          </div>
          );
        })()}
      </div>

      <div className="card" style={{ marginTop: '1rem' }}>
        <div className="between" style={{ marginBottom: '.65rem', flexWrap: 'wrap', gap: '.5rem' }}>
          <div>
            <h2 style={{ margin: 0 }}>Assessor Permit Log</h2>
            <p className="muted" style={{ margin: '.2rem 0 0', fontSize: '.84rem' }}>
              Permit log matching the assessor spreadsheet format with File Date, Status, Closed Date, Permit Type, Permit Date, Owner, Address, Project Value, Proposed Changes, and Assessment Final Date.
            </p>
          </div>
          <div className="actions">
            <a className="btn sm primary" href={`/api/permits/reports/assessor.csv?${assessorQs}`} download="assessor-permit-log.csv">
              Export CSV
            </a>
            <a className="btn sm" href={`/api/permits/reports/assessor.pdf?${assessorQs}`} target="_blank" rel="noreferrer">
              Export PDF
            <span className="sr-only"> (opens in new tab)</span></a>
          </div>
        </div>
        <div className="row" style={{ marginBottom: '.75rem', alignItems: 'flex-end' }}>
          <div className="field" style={{ minWidth: 140 }}>
            <label htmlFor="permitsreportspage-date-field">Date Field</label>
            <select id="permitsreportspage-date-field" value={assessorDateField} onChange={(e) => setAssessorDateField(e.target.value)}>
              <option value="issued">Permit / Issued Date</option>
              <option value="filed">File Date</option>
              <option value="closed">Closed Date</option>
            </select>
          </div>
          <div className="field" style={{ minWidth: 140 }}>
            <label htmlFor="permitsreportspage-from">From</label>
            <input id="permitsreportspage-from" type="date" value={assessorStart} onChange={(e) => setAssessorStart(e.target.value)} />
          </div>
          <div className="field" style={{ minWidth: 140 }}>
            <label htmlFor="permitsreportspage-to">To</label>
            <input id="permitsreportspage-to" type="date" value={assessorEnd} onChange={(e) => setAssessorEnd(e.target.value)} />
          </div>
          <div className="field" style={{ minWidth: 160 }}>
            <label htmlFor="permitsreportspage-permit-status">Permit Status</label>
            <select id="permitsreportspage-permit-status" value={assessorStatus} onChange={(e) => setAssessorStatus(e.target.value)}>
              <option value="all">Issued &amp; Closed</option>
              <option value="all_statuses">All Statuses (Excl. Draft)</option>
              <option value="issued">Issued Only</option>
              <option value="closed">Closed Only</option>
            </select>
          </div>
        </div>
        {assessorLoading ? (
          <LoadingSkeleton variant="table" label="Loading assessor report…" />
        ) : listErrors.assessor ? (
          <div className="error-msg" role="alert">
            {listErrors.assessor} <button type="button" className="btn sm" onClick={loadAssessor}>Try Again</button>
          </div>
        ) : !assessorRows.length ? (
          <EmptyState>No permits match the selected assessor filters.</EmptyState>
        ) : (
          <div role="region" aria-label="Assessor Permit Log" tabIndex={0} style={{ overflowX: 'auto' }}>
            <DataTable aria-label="Assessor Permit Log" style={{ fontSize: '.84rem' }}>
              <thead>
                <tr>
                  <th scope="col">Permit Number</th>
                  <th scope="col">File Date</th>
                  <th scope="col">Status</th>
                  <th scope="col">Closed Date</th>
                  <th scope="col">Permit Type</th>
                  <th scope="col">Permit Date</th>
                  <th scope="col">Owner Name</th>
                  <th scope="col">Owner Address</th>
                  <th scope="col" style={{ textAlign: 'right' }}>Project Value</th>
                  <th scope="col">Current Use Proposed Changes</th>
                  <th scope="col">Assessment Final Date</th>
                </tr>
              </thead>
              <tbody>
                {assessorRows.slice(0, 25).map((r) => (
                  <tr key={r.permit_number}>
                    <td><strong>{r.permit_number}</strong></td>
                    <td>{formatDateOnly(r.file_date, '—')}</td>
                    <td>{r.status || '—'}</td>
                    <td>{formatDateOnly(r.closed_date, '—')}</td>
                    <td>{r.permit_type || r.work_type || '—'}</td>
                    <td>{formatDateOnly(r.permit_date || r.issued_date, '—')}</td>
                    <td>{r.owner_name || '—'}</td>
                    <td>{r.owner_address || r.property_address || '—'}</td>
                    <td style={{ textAlign: 'right' }}>{formatMoney(r.project_value || 0)}</td>
                    <td>{r.project_description || '—'}</td>
                    <td>{formatDateOnly(r.assessment_final_date, '—')}</td>
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr style={{ fontWeight: 700, background: '#f8fafc' }}>
                  <td colSpan={8}>Total Project Value ({assessorRows.length} permits)</td>
                  <td style={{ textAlign: 'right' }}>{formatMoney(assessorTotalValue)}</td>
                  <td colSpan={2} />
                </tr>
              </tfoot>
            </DataTable>
            {assessorRows.length > 25 && (
              <p className="muted" style={{ fontSize: '.82rem', marginTop: '.4rem' }}>
                Showing first 25 of {assessorRows.length} rows — use Export CSV or Export PDF for the full list.
              </p>
            )}
          </div>
        )}
      </div>

      <div className="card" style={{ marginTop: '1rem' }}>
        <div className="between" style={{ marginBottom: '.65rem', flexWrap: 'wrap', gap: '.5rem' }}>
          <div>
            <h2 style={{ margin: 0 }}>Active Building Inspection Summary</h2>
            <p className="muted" style={{ margin: '.2rem 0 0', fontSize: '.84rem' }}>
              Field-ready active permits, pending inspections, As-Built status, and latest staff notes (grouped by status &amp; street in PDF).
            </p>
          </div>
          <div className="actions">
            <a className="btn sm primary" href={`/api/permits/reports/inspector.pdf?${inspectorQs}`} target="_blank" rel="noreferrer">
              Export PDF
            <span className="sr-only"> (opens in new tab)</span></a>
            <a className="btn sm" href={`/api/permits/reports/inspector.csv?${inspectorQs}`} download="building-inspection-summary.csv">
              Export CSV
            </a>
          </div>
        </div>
        <div className="row" style={{ marginBottom: '.75rem', alignItems: 'flex-end' }}>
          <div className="field" style={{ minWidth: 160 }}>
            <label htmlFor="permitsreportspage-assigned-inspector">Assigned Inspector</label>
            <input id="permitsreportspage-assigned-inspector" placeholder="All inspectors" value={inspFilter} onChange={(e) => setInspFilter(e.target.value)} />
          </div>
          <div className="field" style={{ minWidth: 170 }}>
            <label htmlFor="permitsreportspage-status-filter">Status Filter</label>
            <select id="permitsreportspage-status-filter" value={inspStatus} onChange={(e) => setInspStatus(e.target.value)}>
              <option value="all">All Active</option>
              <option value="issued">Issued</option>
              <option value="inspection_requested">Inspection Requested</option>
              <option value="as_built_pending">As-Built Pending</option>
            </select>
          </div>
          <div className="field" style={{ minWidth: 140 }}>
            <label htmlFor="permitsreportspage-from-optional">From (Optional)</label>
            <input id="permitsreportspage-from-optional" type="date" value={inspStart} onChange={(e) => setInspStart(e.target.value)} />
          </div>
          <div className="field" style={{ minWidth: 140 }}>
            <label htmlFor="permitsreportspage-to-optional">To (Optional)</label>
            <input id="permitsreportspage-to-optional" type="date" value={inspEnd} onChange={(e) => setInspEnd(e.target.value)} />
          </div>
        </div>
        {inspLoading ? (
          <LoadingSkeleton variant="table" label="Loading inspection summary…" />
        ) : listErrors.inspector ? (
          <div className="error-msg" role="alert">
            {listErrors.inspector} <button type="button" className="btn sm" onClick={loadInspector}>Try Again</button>
          </div>
        ) : !inspRows.length ? (
          <EmptyState>No active permits match the selected inspection filters.</EmptyState>
        ) : (
          <div role="region" aria-label="Active Building Inspection Summary" tabIndex={0} style={{ overflowX: 'auto' }}>
            <DataTable aria-label="Active Building Inspection Summary">
              <thead>
                <tr>
                  <th scope="col">Permit #</th><th scope="col">Address</th><th scope="col">Applicant / Contractor</th>
                  <th scope="col">Permit Type</th><th scope="col">Issued</th><th scope="col">Pending Inspections</th><th scope="col">As-Built</th>
                </tr>
              </thead>
              <tbody>
                {inspRows.slice(0, 25).map((r) => (
                  <tr key={r.permit_number}>
                    <td><strong>{r.permit_number}</strong></td>
                    <td>{r.property_address || '—'}</td>
                    <td>{r.contact || '—'}</td>
                    <td>{r.permit_type || '—'}</td>
                    <td>{formatDateOnly(r.issued_date, '—')}</td>
                    <td>{r.pending_inspections || '—'}</td>
                    <td><span className="badge neutral">{formatStatusLabel(r.as_built_status)}</span></td>
                  </tr>
                ))}
              </tbody>
            </DataTable>
            {inspRows.length > 25 && (
              <p className="muted" style={{ fontSize: '.82rem', marginTop: '.4rem' }}>
                Showing first 25 of {inspRows.length} rows — use Export PDF or Export CSV for the full list.
              </p>
            )}
          </div>
        )}
      </div>
    </section>
  );
}
