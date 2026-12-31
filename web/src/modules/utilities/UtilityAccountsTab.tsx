/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 */

import React, { useCallback, useState } from 'react';
import { api } from '../../core/api.js';
import PageHeader from '../../core/PageHeader.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import { useToast } from '../../core/toast.jsx';
import { useLoad } from '../../core/useLoad.js';
import { fetchAllPages } from '../../core/fetchAllPages.js';
import { FilterSelect } from '../../core/FilterChips.jsx';
import { rowsFor } from '../../core/filterChoices.js';
import type { FilterChoice } from '../../core/filterChoices.js';
import LoadError from '../../core/LoadError.jsx';
import UtilityAccountsTable, { sideOf } from './UtilityAccountsTable.jsx';
import UtilityNewAccountForm from './UtilityNewAccountForm.jsx';
import UtilityTransferForm, { useAccountTransfer } from './UtilityAccountTransfer.jsx';
import type { Thrown, UtilityAccount } from './types.js';
import { SEARCH_LENGTH, hasEveryWord } from '../../core/searchWords.js';
import type { UtilityAccountOut } from '../../core/apiTypes/index.js';

const hasStatus = (status: string) => (a: UtilityAccount) => (a.status || 'active') === status;

const STATUS_CHOICES: FilterChoice<UtilityAccount>[] = [
  { id: 'all', label: 'All Statuses' },
  { id: 'active', label: 'Active', test: hasStatus('active') },
  { id: 'pending', label: 'Pending Applications', test: hasStatus('pending') },
  { id: 'closed', label: 'Closed / Transferred', test: hasStatus('closed') },
];

const SIDE_CHOICES: FilterChoice<UtilityAccount>[] = [
  { id: 'all', label: 'Inside and Outside' },
  { id: 'inside', label: 'Inside the city', test: (a) => !a.outside_city },
  { id: 'outside', label: 'Outside the city', test: (a) => Boolean(a.outside_city) },
];

export default function UtilityAccountsTab({ outsideRatesMissing = false }: { outsideRatesMissing?: boolean }) {
  const showToast = useToast();
  const [accounts, setAccounts] = useState<UtilityAccount[]>([]);
  const [statusFilter, setStatusFilter] = useState('all');
  const [sideFilter, setSideFilter] = useState('all');
  const [q, setQ] = useState('');
  const [showNew, setShowNew] = useState(false);

  const fetchAccounts = useCallback(async () => {
    const list = await fetchAllPages<UtilityAccountOut>('/api/utilities/accounts', { firstPageBare: true });
    setAccounts(Array.isArray(list) ? list : []);
  }, []);
  const { loading, loadError, reload: load } = useLoad(fetchAccounts, 'Could not load utility accounts');

  const found = accounts.filter((a) => (
    hasEveryWord(q, a.account_number, a.customer_name, a.service_address, a.parcel_id, a.meter_id)
  ));
  const forStatus = rowsFor(found, SIDE_CHOICES, sideFilter);
  const forSide = rowsFor(found, STATUS_CHOICES, statusFilter);
  const filtered = rowsFor(forStatus, STATUS_CHOICES, statusFilter);

  const transfer = useAccountTransfer(load);

  const handleApprove = async (acct: UtilityAccount) => {
    const url = `/api/utilities/accounts/${acct.id}/approve`;
    try {
      await api(url, { method: 'POST' });
      showToast(`Approved ${acct.account_number}`, 'ok');
      await load();
    } catch (err) {
      showToast((err as Thrown).message || 'Failed to approve application', 'error');
    }
  };

  const handleSide = async (acct: UtilityAccount) => {
    const outside = !acct.outside_city;
    try {
      const saved = await api<UtilityAccountOut>(`/api/utilities/accounts/${acct.id}`, { method: 'PATCH', body: JSON.stringify({ outside_city: outside }) });
      setAccounts((list) => list.map((a) => (a.id === acct.id ? saved : a)));
      showToast(
        `${acct.account_number} is now ${sideOf(outside)}. This counts from its next statement.${
          outside && outsideRatesMissing ? ' No outside rates are entered yet, so it cannot be billed from meter readings until they are.' : ''}`,
        'ok',
      );
    } catch (err) {
      showToast((err as Thrown).message || 'Failed to change the account', 'error');
    }
  };

  return (
    <div className="stack-lg">
      <PageHeader
        title="Accounts & Transfers"
        subtitle="Manage customer accounts tied to water meters and parcels, approve new resident applications, and transfer meters when properties change hands."
        actions={(
          <button type="button" className="btn primary" aria-expanded={showNew} onClick={() => setShowNew((v) => !v)}>
            {showNew ? 'Cancel' : '+ New Utility Account'}
          </button>
        )}
      />
      <div className="card">
        <UtilityNewAccountForm open={showNew} setShowNew={setShowNew} load={load} />

        <div className="row gap-below">
          <input maxLength={SEARCH_LENGTH} aria-label="Search account #, customer, meter ID, parcel, or address"
            className="field-lg"
            placeholder="Search account #, customer, meter ID, parcel, or address…"
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
          <FilterSelect label="Status Filter" className="inline-select" choices={STATUS_CHOICES} rows={forStatus} value={statusFilter} onChange={setStatusFilter} />
          <FilterSelect label="Location Filter" className="inline-select" choices={SIDE_CHOICES} rows={forSide} value={sideFilter} onChange={setSideFilter} />
        </div>

        {outsideRatesMissing && accounts.some((a) => a.outside_city && a.status !== 'closed') && (
          <p className="notice warning">
            Some accounts are outside the city, but no outside rates are entered. Those accounts cannot be billed from meter
            readings until you enter the rates under Rates &amp; City Rules.
          </p>
        )}

        {loading ? (
          <LoadingSkeleton variant="table" label="Loading accounts…" />
        ) : loadError ? (
          <LoadError message={loadError} onRetry={load} />
        ) : !filtered.length ? (
          <EmptyState>No utility accounts match your filter.</EmptyState>
        ) : (
          <UtilityAccountsTable accounts={filtered} onApprove={handleApprove} onTransfer={transfer.openTransfer} onChangeSide={handleSide} />
        )}
      </div>

      {transfer.transferSource && <UtilityTransferForm transfer={transfer} />}
    </div>
  );
}
