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

const NOTHING = { summary: { total: 0, business_licenses: 0, compliance_programs: 0, contractors: 0 }, items: [] };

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
      const res = await api(`/api/permits/renewals/upcoming?days=${days}`);
      if (seq !== seqRef.current) return;
      setData(res || NOTHING);
      setLoadError('');
    } catch (err) {
      if (seq !== seqRef.current) return;
      setData(NOTHING); // bills are never made from the list of another window
      setLoadError(err.message || 'Failed to load upcoming renewals');
    } finally {
      if (seq === seqRef.current) setLoading(false);
    }
  }, [days]);

  useEffect(() => { load(); }, [load]);

  const pendingCount = (data.items || []).filter((it) => !it.bill_exists).length;

  const [generateError, setGenerateError] = useState(null);

  async function handleGenerate() {
    if (!(await confirmAction({
      message: `Create ${pendingCount} renewal bill(s)${sendEmails ? ' and email a notice for each one that has an address' : ''}?`,
      confirmLabel: 'Generate Bills',
    }))) return;
    setGenerateError(null);
    setGenerating(true);
    try {
      const res = await api('/api/permits/renewals/generate', {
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
      <div className="between" style={{ marginBottom: '1rem', flexWrap: 'wrap', gap: '.5rem' }}>
        <div>
          <h1 style={{ margin: 0 }}>Recurring Renewals</h1>
          <p className="muted" style={{ margin: '.2rem 0 0' }}>
            Generate renewal notices &amp; bills 30/60 days before expiration across Annual Licenses, Rental/Fire Inspections, and Contractor Registrations.
          </p>
        </div>
        <div className="actions">
          <BusyButton type="button" className="btn sm" onClick={load} busy={loading}>Refresh</BusyButton>
          <BusyButton type="button" className="btn sm primary" onClick={handleGenerate} busy={generating || loading || !pendingCount}>
            {generating ? 'Generating…' : 'Generate Renewal Bills & Notices'}
          </BusyButton>
        </div>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(175px, 1fr))', gap: '.75rem', marginBottom: '1rem' }}>
        <div className="card" style={{ margin: 0 }}>
          <div className="muted" style={{ fontSize: '.8rem' }}>Total Upcoming ({days}d)</div>
          <div style={{ fontSize: '1.6rem', fontWeight: 700 }}>{s.total}</div>
        </div>
        <div className="card" style={{ margin: 0 }}>
          <div className="muted" style={{ fontSize: '.8rem' }}>Annual Licenses</div>
          <div style={{ fontSize: '1.6rem', fontWeight: 700 }}>{s.business_licenses}</div>
        </div>
        <div className="card" style={{ margin: 0 }}>
          <div className="muted" style={{ fontSize: '.8rem' }}>Rental / Fire Inspections</div>
          <div style={{ fontSize: '1.6rem', fontWeight: 700 }}>{s.compliance_programs}</div>
        </div>
        <div className="card" style={{ margin: 0 }}>
          <div className="muted" style={{ fontSize: '.8rem' }}>Contractor Registrations</div>
          <div style={{ fontSize: '1.6rem', fontWeight: 700 }}>{s.contractors}</div>
        </div>
      </div>

      <div className="card" style={{ marginBottom: '1rem' }}>
        <h2 style={{ marginTop: 0 }}>Renewal Generation Settings</h2>
        <FormError error={generateError} />
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(230px, 100%), 1fr))', gap: '.75rem', alignItems: 'end' }}>
          <div>
            <label htmlFor="renewalspage-lookahead-window" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Lookahead Window</label>
            <select id="renewalspage-lookahead-window" className="input" value={days} onChange={(e) => setDays(Number(e.target.value))}>
              <option value={30}>Next 30 Days (incl. expired in last 90 days)</option>
              <option value={60}>Next 60 Days (incl. expired in last 90 days)</option>
              <option value={90}>Next 90 Days (incl. expired in last 90 days)</option>
            </select>
          </div>
          <div>
            <label htmlFor="renewalspage-default-license-fee" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Default License Fee ($)</label>
            <input id="renewalspage-default-license-fee" name="default_license_fee" className="input" value={licenseFee} onChange={(e) => setLicenseFee(e.target.value)} />
          </div>
          <div>
            <label htmlFor="renewalspage-default-inspection-fee" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Default Inspection Fee ($)</label>
            <input id="renewalspage-default-inspection-fee" name="default_compliance_fee" className="input" value={complianceFee} onChange={(e) => setComplianceFee(e.target.value)} />
          </div>
          <div>
            <label htmlFor="renewalspage-default-contractor-fee" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Default Contractor Fee ($)</label>
            <input id="renewalspage-default-contractor-fee" name="default_contractor_fee" className="input" value={contractorFee} onChange={(e) => setContractorFee(e.target.value)} />
          </div>
          <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', paddingBottom: '.35rem' }}>
            <input type="checkbox" checked={sendEmails} onChange={(e) => setSendEmails(e.target.checked)} />
            Send Email Notices
          </label>
        </div>
      </div>

      <div className="card">
        <h2 style={{ marginTop: 0 }}>Upcoming &amp; Expired Renewals</h2>
        {loading ? (
          <LoadingSkeleton variant="table" label="Loading upcoming renewals…" />
        ) : loadError ? (
          <div className="error-msg" role="alert">
            {loadError} <button type="button" className="btn sm" onClick={load}>Try Again</button>
          </div>
        ) : !(data.items || []).length ? (
          <EmptyState>No licenses, inspections, or contractor registrations expiring within {days} days.</EmptyState>
        ) : (
          <div role="region" tabIndex={0} aria-label="Upcoming & Expired Renewals" style={{ overflowX: 'auto' }}>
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
                    <div className="muted" style={{ fontSize: '.8rem' }}>{it.address || it.email || '—'}</div>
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
                      <span className="muted" style={{ fontSize: '.82rem' }}>Not generated</span>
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
