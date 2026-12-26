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

import React, { useCallback, useEffect, useState, useRef } from 'react';
import { api, formatDateOnly } from '../../core/api.js';
import DataTable from '../../core/DataTable.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import FormError from '../../core/FormError.jsx';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { useToast } from '../../core/toast.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import { useKeepFocus } from '../../core/useKeepFocus.js';
import type { UpcomingRenewals } from './types.js';
import { mailIsSetUp } from '../../core/mailStatus.js';
import MailOffNote from '../../core/MailOffNote.jsx';

const NOTHING: Omit<UpcomingRenewals, 'days_ahead'> = { summary: { total: 0, business_licenses: 0, compliance_programs: 0, contractors: 0 }, items: [] };

export default function RenewalsPage() {
  const keepRef = useKeepFocus();
  const [days, setDays] = useState(60);
  const [licenseFee, setLicenseFee] = useState('100.00');
  const [complianceFee, setComplianceFee] = useState('75.00');
  const [contractorFee, setContractorFee] = useState('100.00');
  const [sendEmails, setSendEmails] = useState(true);
  const [data, setData] = useState(NOTHING);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [generating, setGenerating] = useState(false);
  const toast = useToast();
  const seqRef = useRef(0);

  const load = useCallback(async () => {
    const seq = ++seqRef.current;
    setLoading(true);
    try {
      const res = await api<UpcomingRenewals | null>(`/api/permits/renewals/upcoming?days=${days}`);
      if (seq !== seqRef.current) return;
      setData(res || NOTHING);
      setLoadError('');
    } catch (err) {
      if (seq !== seqRef.current) return;
      setData(NOTHING); // bills are never made from the list of another window
      setLoadError((err as Error).message || 'Failed to load upcoming renewals');
    } finally {
      if (seq === seqRef.current) setLoading(false);
    }
  }, [days]);

  useEffect(() => { load(); }, [load]);

  const pendingCount = (data.items || []).filter((it) => !it.bill_exists).length;

  const nothingToBill = loading || loadError || pendingCount ? ''
    : data.items?.length ? `Everything that expires within ${days} days already has a renewal bill.` : `Nothing expires within ${days} days, so there is nothing to bill.`;

  const [generateError, setGenerateError] = useState<unknown>(null);

  async function handleGenerate() {
    let emails = '';
    if (sendEmails) {
      emails = (await mailIsSetUp()) === false
        ? '. Outgoing email is not set up, so no notice will be emailed'
        : ' and email a notice for each one that has an address';
    }
    if (!(await confirmAction({
      message: `Create ${pendingCount} renewal bill(s)${emails}?`,
      confirmLabel: 'Generate Bills',
    }))) return;
    setGenerateError(null);
    setGenerating(true);
    try {
      const res = await api<{ created_bills: number; emailed: number }>('/api/permits/renewals/generate', {
        method: 'POST',
        body: JSON.stringify({
          days_ahead: Number(days),
          default_license_fee: licenseFee,
          default_compliance_fee: complianceFee,
          default_contractor_fee: contractorFee,
          send_emails: sendEmails,
        }),
      });
      toast(`Generated ${res.created_bills} renewal bill(s) and sent ${res.emailed} notice(s)`);
      await load();
    } catch (err) {
      setGenerateError(err);
    } finally {
      setGenerating(false);
    }
  }

  const s = data.summary || { total: 0, business_licenses: 0, compliance_programs: 0, contractors: 0 };

  return (
    <section ref={keepRef} id="section-renewals">
      <div className="between gap-below">
        <div>
          <h1 className="flush">Recurring Renewals</h1>
          <p className="muted subtitle">
            Generate renewal notices &amp; bills 30/60 days before expiration across Annual Licenses, Rental/Fire Inspections, and Contractor Registrations.
          </p>
        </div>
        <div className="actions">
          <BusyButton type="button" className="btn sm" onClick={load} busy={loading}>Refresh</BusyButton>
          <BusyButton type="button" className="btn sm primary" onClick={handleGenerate} busy={generating || loading} unavailable={!pendingCount} aria-describedby={nothingToBill ? 'renewals-nothing-to-bill' : undefined}>
            {generating ? 'Generating…' : 'Generate Renewal Bills & Notices'}
          </BusyButton>
        </div>
      </div>
      {nothingToBill && <p id="renewals-nothing-to-bill" className="muted gap-below flush-top">{nothingToBill}</p>}

      <div className="cluster gap-below">
        <div className="card flush grow min-xs">
          <div className="muted small-text">Total Upcoming ({days}d)</div>
          <div className="stat-value-lg">{s.total}</div>
        </div>
        <div className="card flush grow min-xs">
          <div className="muted small-text">Annual Licenses</div>
          <div className="stat-value-lg">{s.business_licenses}</div>
        </div>
        <div className="card flush grow min-xs">
          <div className="muted small-text">Rental / Fire Inspections</div>
          <div className="stat-value-lg">{s.compliance_programs}</div>
        </div>
        <div className="card flush grow min-xs">
          <div className="muted small-text">Contractor Registrations</div>
          <div className="stat-value-lg">{s.contractors}</div>
        </div>
      </div>

      <div className="card">
        <h2 className="flush-top">Renewal Generation Settings</h2>
        <FormError error={generateError} />
        <MailOffNote>renewal bills are made without any email notice.</MailOffNote>
        <div className="card-grid align-end">
          <div>
            <label htmlFor="renewalspage-lookahead-window" className="muted hint-label">Lookahead Window</label>
            <select id="renewalspage-lookahead-window" className="input" value={days} onChange={(e) => setDays(Number(e.target.value))}>
              <option value={30}>Next 30 Days (incl. expired in last 90 days)</option>
              <option value={60}>Next 60 Days (incl. expired in last 90 days)</option>
              <option value={90}>Next 90 Days (incl. expired in last 90 days)</option>
            </select>
          </div>
          <div>
            <label htmlFor="renewalspage-default-license-fee" className="muted hint-label">Default License Fee ($)</label>
            <input id="renewalspage-default-license-fee" name="default_license_fee" className="input" value={licenseFee} onChange={(e) => setLicenseFee(e.target.value)} />
          </div>
          <div>
            <label htmlFor="renewalspage-default-inspection-fee" className="muted hint-label">Default Inspection Fee ($)</label>
            <input id="renewalspage-default-inspection-fee" name="default_compliance_fee" className="input" value={complianceFee} onChange={(e) => setComplianceFee(e.target.value)} />
          </div>
          <div>
            <label htmlFor="renewalspage-default-contractor-fee" className="muted hint-label">Default Contractor Fee ($)</label>
            <input id="renewalspage-default-contractor-fee" name="default_contractor_fee" className="input" value={contractorFee} onChange={(e) => setContractorFee(e.target.value)} />
          </div>
          <label className="check-option pad-below">
            <input type="checkbox" checked={sendEmails} onChange={(e) => setSendEmails(e.target.checked)} />
            Send Email Notices
          </label>
        </div>
      </div>

      <div className="card">
        <h2 className="flush-top">Upcoming &amp; Expired Renewals</h2>
        {loading ? (
          <LoadingSkeleton variant="table" label="Loading upcoming renewals…" />
        ) : loadError ? (
          <div className="error-msg" role="alert">
            {loadError} <button type="button" className="btn sm" onClick={load}>Try Again</button>
          </div>
        ) : !(data.items || []).length ? (
          <EmptyState>No licenses, inspections, or contractor registrations expiring within {days} days.</EmptyState>
        ) : (
          <div role="region" tabIndex={0} aria-label="Upcoming & Expired Renewals" className="scroll-x">
          <DataTable aria-label="Upcoming & Expired Renewals">
            <thead>
              <tr>
                <th scope="col">Category</th>
                <th scope="col">Reference</th>
                <th scope="col">Entity / Address</th>
                <th scope="col">Expires / Due</th>
                <th scope="col">Window</th>
                <th scope="col">Renewal Bill</th>
              </tr>
            </thead>
            <tbody>
              {(data.items || []).map((it) => (
                <tr key={it.bill_reference}>
                  <td>{it.category_label}</td>
                  <td><strong>{it.reference}</strong></td>
                  <td>
                    <div>{it.entity_name}</div>
                    <div className="muted small-text">{it.address || it.email || '—'}</div>
                  </td>
                  <td>{formatDateOnly(it.expires_at, '—')}</td>
                  <td>
                    {it.days_remaining < 0 ? (
                      <span className="badge disabled">Expired ({Math.abs(it.days_remaining)}d)</span>
                    ) : (
                      <span className="badge draft">In {it.days_remaining}d</span>
                    )}
                  </td>
                  <td>
                    {it.bill_exists ? (
                      <span className={`badge ${it.payment_status === 'paid' ? 'final' : ''}`}>
                        {it.bill_reference}{it.payment_status ? ` (${it.payment_status})` : ''}
                      </span>
                    ) : (
                      <span className="muted small-text">Not generated</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </DataTable>
          </div>
        )}
      </div>
    </section>
  );
}
