/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 */

import React, { useRef, useState } from 'react';
import CsvLink from '../../core/CsvLink.jsx';
import { useFeature } from '../../core/features.js';
import DataTable from '../../core/DataTable.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import StatusBadge from '../../core/StatusBadge.jsx';
import { api, formatMoney } from '../../core/api.js';
import { useToast } from '../../core/toast.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import { refresh } from '../../core/loaded.js';
import { useApi } from '../../core/useApi.js';
import { focusElement } from '../../core/useViewFocus.js';
import NoParcelAccounts from './NoParcelAccounts.jsx';
import LoadError from '../../core/LoadError.jsx';
import LateFeeAgingCard from './LateFeeAgingCard.jsx';
import TaxRollRule from './TaxRollRule.jsx';
import type { TaxRoll, Thrown, UtilitySettings } from './types.js';
import { todayIso } from '../../core/cityTime.js';
import { counted } from '../../core/words.js';
import type { LateFeesOut, TaxCertifiedOut, TaxRollOut } from '../../core/apiTypes/index.js';

// The most accounts the server puts in one tax roll PDF.
const ACCOUNTS_PER_PDF = 3000;

/** The PDFs that together hold the whole roll, each named by the accounts in it. */
function rollPdfs(year: string, which: 'pending' | 'certified', count: number) {
  const url = `/api/utilities/tax-certification.pdf?year=${encodeURIComponent(year)}&roll=${which}`;
  if (!(count > ACCOUNTS_PER_PDF)) return [{ href: url, range: '' }];
  return Array.from({ length: Math.ceil(count / ACCOUNTS_PER_PDF) }, (_, at) => ({
    href: `${url}&part=${at + 1}`,
    range: `, accounts ${at * ACCOUNTS_PER_PDF + 1} to ${Math.min(count, (at + 1) * ACCOUNTS_PER_PDF)}`,
  }));
}

const EMPTY_ROLL: Partial<TaxRoll> = { items: [], count: 0, total_certified: 0 };

function useRoll(year: string) {
  const { data, loading, error, reload } = useApi<TaxRollOut>(
    `/api/utilities/tax-certification?year=${encodeURIComponent(year)}`, { fallback: 'Could not load tax certification roll' },
  );
  const roll: Partial<TaxRoll> = (!error && data) || EMPTY_ROLL; // nothing is certified from a roll that may be out of date
  return { roll, loading, loadError: error, reload };
}

export default function UtilityDelinquencyTab({ settings }: { settings: UtilitySettings | null }) {
  const lateFeesOn = useFeature('utilities', 'late_fees');
  const showToast = useToast();
  const rollHeading = useRef<HTMLHeadingElement | null>(null);
  const [year, setYear] = useState(todayIso().slice(0, 4));
  const { roll, loading, loadError, reload } = useRoll(year);
  const [applyingLate, setApplyingLate] = useState(false);
  const [certifying, setCertifying] = useState(false);

  const handleApplyLateFees = async () => {
    setApplyingLate(true);
    try {
      const res = await api<LateFeesOut>('/api/utilities/apply-late-fees', { method: 'POST' });
      showToast(
        res.applied ? `Applied late fees to ${counted(res.applied, 'overdue utility bill')} (${res.emailed} emailed)` : `No overdue utility bills need a late fee${res.left_out ? `. ${res.left_out}` : ''}`,
        'ok',
      );
      await refresh('/api/utilities', '/api/payments');
    } catch (err) {
      showToast((err as Thrown).message || 'Could not apply late fees', 'error');
    } finally {
      setApplyingLate(false);
    }
  };

  const noParcel = roll.no_parcel || [];

  const handleParcelSaved = async () => {
    await refresh('/api/utilities');
    // The row, with the pressed button, has just moved to the roll.
    focusElement(rollHeading.current);
  };

  const handleCertify = async () => {
    setCertifying(true);
    try {
      const res = await api<TaxCertifiedOut>(`/api/utilities/tax-certification/certify?year=${encodeURIComponent(year)}`, { method: 'POST' });
      const leftOut = res.no_parcel?.length ? `. Left out, with no parcel ID: ${res.no_parcel.join(', ')}` : '';
      showToast(`Certified ${counted(res.certified_count, 'account')} to ${res.year} property taxes${leftOut}`, 'ok');
      await refresh('/api/utilities');
    } catch (err) {
      showToast((err as Thrown).message || 'Certification failed', 'error');
    } finally {
      setCertifying(false);
    }
  };

  return (
    <div className="stack-lg">
      <h1 className="flush">{lateFeesOn ? 'Late Fees & Tax Roll' : 'Tax Roll'}</h1>
      {lateFeesOn && (
        <LateFeeAgingCard settings={settings} applyingLate={applyingLate} onApply={handleApplyLateFees} />
      )}

      <div className="card">
        <div className="between gap-below">
          <div>
            <h2 className="card-title" ref={rollHeading} tabIndex={-1}>Year-End Delinquent Utility Roll (Certify to Property Taxes)</h2>
            <TaxRollRule settings={settings} />
          </div>
          <div className="actions">
            <label className="icon-label small-text">
              <span>Tax Year</span>
              <input type="number" className="input-xs" value={year} onChange={(e) => setYear(e.target.value)} />
            </label>
            <CsvLink className="btn sm" href={`/api/utilities/tax-certification.csv?year=${encodeURIComponent(year)}&roll=pending`}>
              Export CSV
            </CsvLink>
            {rollPdfs(year, 'pending', roll.count ?? 0).map(({ href, range }) => (
              <a key={href} className="btn sm" href={href} target="_blank" rel="noreferrer">
                Generate Tax Roll PDF{range}<span className="sr-only"> (opens in new tab)</span>
              </a>
            ))}
            <BusyButton type="button" className="btn sm primary" busy={certifying || roll.count === 0} onClick={handleCertify}>
              {certifying ? 'Certifying…' : `Certify ${counted(roll.count, 'Account')}`}
            </BusyButton>
          </div>
        </div>

        {!loading && (roll.certified_count ?? 0) > 0 && (
          <p className="flush gap-below">
            {counted(roll.certified_count, 'account')} totaling {formatMoney(Number(roll.certified_total || 0))} already certified for {year}:{' '}
            <CsvLink href={`/api/utilities/tax-certification.csv?year=${encodeURIComponent(year)}&roll=certified`}>Certified roll CSV</CsvLink>
            {rollPdfs(year, 'certified', roll.certified_count ?? 0).map(({ href, range }) => (
              <React.Fragment key={href}>
                {' · '}
                <a href={href} target="_blank" rel="noreferrer">
                  Certified roll PDF{range}<span className="sr-only"> (opens in new tab)</span>
                </a>
              </React.Fragment>
            ))}
          </p>
        )}

        {loading ? (
          <LoadingSkeleton variant="table" label="Loading delinquent roll…" />
        ) : loadError ? (
          <LoadError message={loadError} onRetry={reload} />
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
                    <td><StatusBadge kind="utility_account_status" status={it.status} /></td>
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
