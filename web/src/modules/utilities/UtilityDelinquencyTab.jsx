/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 */

import React, { useCallback, useRef, useState } from 'react';
import { useFeature } from '../../core/features.js';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import DataTable from '../../core/DataTable.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import StatusBadge from '../../core/StatusBadge.jsx';
import { api, formatMoney } from '../../core/api.js';
import { centsToAmount } from '../../core/billPayments.js';
import { useToast } from '../../core/toast.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import { useLoad } from '../../core/useLoad.js';
import { focusElement } from '../../core/useViewFocus.js';
import NoParcelAccounts from './NoParcelAccounts.jsx';

function lateFeeRule(settings) {
  const flat = `${formatMoney(Number(settings.late_fee_flat || 0))}`;
  const pct = `${Number(settings.late_penalty_pct || 0).toFixed(2)}% of unpaid balance`;
  if (settings.late_fee_mode === 'flat') return `${flat} flat fee`;
  return settings.late_fee_mode === 'both' ? `${flat} + ${pct}` : pct;
}

export default function UtilityDelinquencyTab({ settings }) {
  const lateFeesOn = useFeature('utilities', 'late_fees');
  const showToast = useToast();
  const rollHeading = useRef(null);
  const [year, setYear] = useState(String(new Date().getFullYear()));
  const [roll, setRoll] = useState(
    /** @type {{ items: any[], count: number, total_certified: number, certified_count?: number, certified_total?: number, no_parcel?: any[] }} */
    ({ items: [], count: 0, total_certified: 0 }),
  );
  const [applyingLate, setApplyingLate] = useState(false);
  const [certifying, setCertifying] = useState(false);

  const fetchRoll = useCallback(async () => {
    try {
      const data = await api(`/api/utilities/tax-certification?year=${encodeURIComponent(year)}`);
      setRoll(data || { items: [], count: 0, total_certified: 0 });
    } catch (err) {
      setRoll({ items: [], count: 0, total_certified: 0 }); // never show another year's roll
      throw err;
    }
  }, [year]);
  const { loading, loadError, reload: loadRoll } = useLoad(fetchRoll, 'Could not load tax certification roll');

  const handleApplyLateFees = async () => {
    setApplyingLate(true);
    try {
      const preview = await api('/api/utilities/apply-late-fees?dry_run=true', { method: 'POST' });
      if (!preview.applied) {
        showToast('No overdue utility bills need a late fee', 'ok');
        return;
      }
      const ok = await confirmAction({
        title: 'Apply late fees?',
        message: `Add late fees totaling $${centsToAmount(preview.fee_total_cents)} to ${preview.applied} overdue utility bill(s) and email ${preview.emails} customer(s)?`,
        confirmLabel: 'Apply late fees',
        danger: true,
      });
      if (!ok) return;
      const res = await api('/api/utilities/apply-late-fees', { method: 'POST' });
      showToast(`Applied late fees to ${res.applied} overdue utility bill(s)`, 'ok');
      await loadRoll();
    } catch (err) {
      showToast(err.message || 'Could not apply late fees', 'error');
    } finally {
      setApplyingLate(false);
    }
  };

  const noParcel = roll.no_parcel || [];

  const handleParcelSaved = async () => {
    await loadRoll();
    // The row, with the pressed button, has just moved to the roll.
    focusElement(rollHeading.current);
  };

  const handleCertify = async () => {
    const ok = await confirmAction({
      title: 'Certify to property taxes?',
      message: `Certify ${roll.count} delinquent account(s) totaling ${formatMoney(Number(roll.total_certified || 0))} to ${year} property taxes and clear their utility ledger balances? `
        + (noParcel.length ? `${noParcel.length} more account(s) have no parcel ID. They are left out and keep their balances. ` : '')
        + 'This cannot be undone here. The certified roll stays available to export afterwards.',
      confirmLabel: 'Certify accounts',
      danger: true,
    });
    if (!ok) return;
    setCertifying(true);
    try {
      const res = await api(`/api/utilities/tax-certification/certify?year=${encodeURIComponent(year)}`, { method: 'POST' });
      const leftOut = res.no_parcel?.length ? `. Left out, with no parcel ID: ${res.no_parcel.join(', ')}` : '';
      showToast(`Certified ${res.certified_count} account(s) to ${res.year} property taxes${leftOut}`, 'ok');
      await loadRoll();
    } catch (err) {
      showToast(err.message || 'Certification failed', 'error');
    } finally {
      setCertifying(false);
    }
  };

  return (
    <div className="stack-lg">
      <h1 className="flush">{lateFeesOn ? 'Late Fees & Tax Roll' : 'Tax Roll'}</h1>
      {lateFeesOn && (
        <div className="card">
          <div className="between">
            <div>
              <h2 className="card-title">Late-Fee Aging</h2>
              <p className="muted subtitle">
                City Rule: {settings ? lateFeeRule(settings) : '—'}
                {Number(settings?.late_fee_grace_days || 0) > 0 ? ` (${settings.late_fee_grace_days}-day grace period)` : ''}.
              </p>
            </div>
            <BusyButton type="button" className="btn primary" busy={applyingLate} onClick={handleApplyLateFees}>
              {applyingLate ? 'Applying…' : 'Apply Late Fees to Overdue Utility Bills'}
            </BusyButton>
          </div>
        </div>
      )}

      <div className="card">
        <div className="between gap-below">
          <div>
            <h2 className="card-title" ref={rollHeading} tabIndex={-1}>Year-End Delinquent Utility Roll (Certify to Property Taxes)</h2>
            <p className="muted subtitle">
              Unpaid utility balances over {settings ? `${formatMoney(Number(settings.tax_cert_min_balance || 0))}` : 'the minimum set by the city'}
              {settings?.tax_cert_county_name ? ` for ${settings.tax_cert_county_name}` : ''}.
              {Number(settings?.tax_cert_admin_fee || 0) > 0 ? ` Includes ${formatMoney(Number(settings.tax_cert_admin_fee))} admin fee per account.` : ''}
            </p>
          </div>
          <div className="actions">
            <label className="icon-label small-text">
              <span>Tax Year</span>
              <input type="number" className="input-xs" value={year} onChange={(e) => setYear(e.target.value)} />
            </label>
            <a className="btn sm" href={`/api/utilities/tax-certification.csv?year=${encodeURIComponent(year)}&roll=pending`} download>
              Export CSV
            </a>
            <a className="btn sm" href={`/api/utilities/tax-certification.pdf?year=${encodeURIComponent(year)}&roll=pending`} target="_blank" rel="noreferrer">
              Generate Tax Roll PDF
            <span className="sr-only"> (opens in new tab)</span></a>
            <BusyButton type="button" className="btn sm primary" busy={certifying || roll.count === 0} onClick={handleCertify}>
              {certifying ? 'Certifying…' : `Certify ${roll.count} Account(s)`}
            </BusyButton>
          </div>
        </div>

        {!loading && roll.certified_count > 0 && (
          <p className="flush gap-below">
            {roll.certified_count} account(s) totaling {formatMoney(Number(roll.certified_total || 0))} already certified for {year}:{' '}
            <a href={`/api/utilities/tax-certification.csv?year=${encodeURIComponent(year)}&roll=certified`} download>Certified roll CSV</a>
            {' · '}
            <a href={`/api/utilities/tax-certification.pdf?year=${encodeURIComponent(year)}&roll=certified`} target="_blank" rel="noreferrer">
              Certified roll PDF<span className="sr-only"> (opens in new tab)</span>
            </a>
          </p>
        )}

        {loading ? (
          <LoadingSkeleton variant="table" label="Loading delinquent roll…" />
        ) : loadError ? (
          <div className="error-msg" role="alert">
            {loadError} <button type="button" className="btn sm" onClick={loadRoll}>Try again</button>
          </div>
        ) : !roll.items?.length ? (
          <EmptyState>No unpaid utility accounts currently qualify for {year} property tax certification.</EmptyState>
        ) : (
          <div role="region" aria-label="Delinquent utility accounts" tabIndex={0} className="scroll-x">
            <DataTable aria-label="Delinquent utility accounts">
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
                    <td><StatusBadge status={it.status} /></td>
                    <td>{formatMoney(Number(it.utility_balance || 0))}</td>
                    <td>{formatMoney(Number(it.admin_fee || 0))}</td>
                    <td><strong>{formatMoney(Number(it.total_certified || 0))}</strong></td>
                  </tr>
                ))}
              </tbody>
            </DataTable>
          </div>
        )}

        {!loading && !loadError && noParcel.length > 0 && (
          <NoParcelAccounts accounts={noParcel} onSaved={handleParcelSaved} />
        )}
      </div>
    </div>
  );
}
