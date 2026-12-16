/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 */

import React, { useCallback, useEffect, useState } from 'react';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { api } from '../../core/api.js';
import { useToast } from '../../core/toast.jsx';

export default function UtilityDelinquencyTab({ settings }) {
  const showToast = useToast();
  const [year, setYear] = useState(String(new Date().getFullYear()));
  const [roll, setRoll] = useState({ items: [], count: 0, total_certified: 0 });
  const [loading, setLoading] = useState(true);
  const [applyingLate, setApplyingLate] = useState(false);
  const [certifying, setCertifying] = useState(false);

  const loadRoll = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api(`/api/utilities/tax-certification?year=${encodeURIComponent(year)}`);
      setRoll(data || { items: [], count: 0, total_certified: 0 });
    } catch (err) {
      showToast(err.message || 'Could not load tax certification roll', 'error');
    } finally {
      setLoading(false);
    }
  }, [year, showToast]);

  useEffect(() => {
    loadRoll();
  }, [loadRoll]);

  const handleApplyLateFees = async () => {
    setApplyingLate(true);
    try {
      const res = await api('/api/utilities/apply-late-fees', { method: 'POST' });
      showToast(`Applied late fees to ${res.applied} overdue utility bill(s)`, 'ok');
      await loadRoll();
    } catch (err) {
      showToast(err.message || 'Could not apply late fees', 'error');
    } finally {
      setApplyingLate(false);
    }
  };

  const handleCertify = async () => {
    if (!(await confirmAction(`Certify ${roll.count} delinquent account(s) totaling $${Number(roll.total_certified || 0).toFixed(2)} to ${year} property taxes and clear their utility ledger balances?`))) {
      return;
    }
    setCertifying(true);
    try {
      const res = await api(`/api/utilities/tax-certification/certify?year=${encodeURIComponent(year)}`, { method: 'POST' });
      showToast(`Certified ${res.certified_count} account(s) to ${res.year} property taxes`, 'ok');
      await loadRoll();
    } catch (err) {
      showToast(err.message || 'Certification failed', 'error');
    } finally {
      setCertifying(false);
    }
  };

  return (
    <div style={{ display: 'grid', gap: '1rem' }}>
      <h1 style={{ margin: 0 }}>Delinquency &amp; Tax Certification</h1>
      <div className="card" style={{ padding: '1rem' }}>
        <div className="between" style={{ flexWrap: 'wrap', gap: '.75rem' }}>
          <div>
            <h2 style={{ margin: 0 }}>Late-Fee Aging</h2>
            <p className="muted" style={{ margin: '.2rem 0 0', fontSize: '.85rem' }}>
              City Rule:{' '}
              {settings?.late_fee_mode === 'flat'
                ? `$${Number(settings?.late_fee_flat || 0).toFixed(2)} flat fee`
                : `${Number(settings?.late_penalty_pct || 0).toFixed(2)}% of unpaid balance`}
              {Number(settings?.late_fee_grace_days || 0) > 0 ? ` (${settings.late_fee_grace_days}-day grace period)` : ''}.
            </p>
          </div>
          <button type="button" className="btn primary" disabled={applyingLate} onClick={handleApplyLateFees}>
            {applyingLate ? 'Applying…' : 'Apply Late Fees to Overdue Utility Bills'}
          </button>
        </div>
      </div>

      <div className="card" style={{ padding: '1rem' }}>
        <div className="between" style={{ marginBottom: '.75rem', flexWrap: 'wrap', gap: '.75rem' }}>
          <div>
            <h2 style={{ margin: 0 }}>Year-End Delinquent Utility Roll (Certify to Property Taxes)</h2>
            <p className="muted" style={{ margin: '.2rem 0 0', fontSize: '.85rem' }}>
              Unpaid utility balances over ${Number(settings?.tax_cert_min_balance || 0).toFixed(2)}
              {settings?.tax_cert_county_name ? ` for ${settings.tax_cert_county_name}` : ''}.
              {Number(settings?.tax_cert_admin_fee || 0) > 0 ? ` Includes $${Number(settings.tax_cert_admin_fee).toFixed(2)} admin fee per account.` : ''}
            </p>
          </div>
          <div className="actions" style={{ alignItems: 'center' }}>
            <label style={{ display: 'flex', alignItems: 'center', gap: '.35rem', fontSize: '.85rem' }}>
              <span>Tax Year</span>
              <input type="number" style={{ width: '90px' }} value={year} onChange={(e) => setYear(e.target.value)} />
            </label>
            <a className="btn sm" href={`/api/utilities/tax-certification.csv?year=${encodeURIComponent(year)}`} download>
              Export CSV
            </a>
            <a className="btn sm" href={`/api/utilities/tax-certification.pdf?year=${encodeURIComponent(year)}`} target="_blank" rel="noreferrer">
              Generate Tax Roll PDF
            <span className="sr-only"> (opens in new tab)</span></a>
            <button type="button" className="btn sm primary" disabled={certifying || roll.count === 0} onClick={handleCertify}>
              {certifying ? 'Certifying…' : `Certify ${roll.count} Account(s)`}
            </button>
          </div>
        </div>

        {loading ? (
          <p className="muted">Loading delinquent roll…</p>
        ) : !roll.items?.length ? (
          <p className="muted">No unpaid utility accounts currently qualify for {year} property tax certification.</p>
        ) : (
          <div role="region" aria-label="Delinquent utility accounts" tabIndex={0} style={{ overflowX: 'auto' }}>
            <table aria-label="Delinquent utility accounts">
              <thead>
                <tr>
                  <th scope="col">Parcel ID</th>
                  <th scope="col">Service Address</th>
                  <th scope="col">Account #</th>
                  <th scope="col">Customer / Owner</th>
                  <th scope="col">Status</th>
                  <th scope="col">Utility Balance</th>
                  <th scope="col">Admin Fee</th>
                  <th scope="col">Total Certified</th>
                </tr>
              </thead>
              <tbody>
                {roll.items.map((it) => (
                  <tr key={it.account_id}>
                    <td>{it.parcel_id || '—'}</td>
                    <td>{it.service_address || '—'}</td>
                    <td><code>{it.account_number}</code></td>
                    <td>{it.customer_name}</td>
                    <td><span className="badge draft">{it.status}</span></td>
                    <td>${Number(it.utility_balance || 0).toFixed(2)}</td>
                    <td>${Number(it.admin_fee || 0).toFixed(2)}</td>
                    <td><strong>${Number(it.total_certified || 0).toFixed(2)}</strong></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
