/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 */

import React, { useCallback, useMemo, useState } from 'react';
import { api } from '../../core/api.js';
import PageHeader from '../../core/PageHeader.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { useToast } from '../../core/toast.jsx';
import { useLoad } from '../../core/useLoad.js';
import { fetchAllPages } from '../../core/fetchAllPages.js';
import LoadError from '../../core/LoadError.jsx';
import UtilityAccountsTable, { sideOf } from './UtilityAccountsTable.jsx';
import UtilityNewAccountForm from './UtilityNewAccountForm.jsx';
import UtilityTransferForm, { useAccountTransfer } from './UtilityAccountTransfer.jsx';
import type { Thrown, UtilityAccount } from './types.js';

export default function UtilityAccountsTab({ outsideRatesMissing = false }: { outsideRatesMissing?: boolean }) {
  const showToast = useToast();
  const [accounts, setAccounts] = useState<UtilityAccount[]>([]);
  const [statusFilter, setStatusFilter] = useState('all');
  const [sideFilter, setSideFilter] = useState('all');
  const [q, setQ] = useState('');
  const [showNew, setShowNew] = useState(false);

  const fetchAccounts = useCallback(async () => {
    const list = await fetchAllPages('/api/utilities/accounts', { firstPageBare: true });
    setAccounts(Array.isArray(list) ? list : []);
  }, []);
  const { loading, loadError, reload: load } = useLoad(fetchAccounts, 'Could not load utility accounts');

  const filtered = useMemo(() => {
    const ql = q.trim().toLowerCase();
    return accounts.filter((a) => {
      if (statusFilter !== 'all' && (a.status || 'active') !== statusFilter) return false;
      if (sideFilter !== 'all' && Boolean(a.outside_city) !== (sideFilter === 'outside')) return false;
      if (!ql) return true;
      const hay = `${a.account_number} ${a.customer_name} ${a.service_address} ${a.parcel_id} ${a.meter_id}`.toLowerCase();
      return hay.includes(ql);
    });
  }, [accounts, statusFilter, sideFilter, q]);

  const transfer = useAccountTransfer(load);

  const handleApprove = async (acct: UtilityAccount) => {
    const url = `/api/utilities/accounts/${acct.id}/approve`;
    try {
      try {
        await api(url, { method: 'POST' });
      } catch (err) {
        const { status, message } = err as Thrown & { status?: number }; // api's ApiError carries the status
        const unpaid = /unpaid balance/i.test(message || '');
        if (status !== 409 || !(unpaid || /will close active account/i.test(message || ''))) throw err;
        const ok = await confirmAction({
          title: 'Close the prior account?',
          message,
          confirmLabel: 'Close it and approve',
          danger: true,
        });
        if (!ok) return;
        await api(`${url}?${unpaid ? 'force_close_with_balance' : 'confirm_close_existing'}=true`, { method: 'POST' });
      }
      showToast(`Approved ${acct.account_number}`, 'ok');
      await load();
    } catch (err) {
      showToast((err as Thrown).message || 'Failed to approve application', 'error');
    }
  };

  const handleSide = async (acct: UtilityAccount) => {
    const outside = !acct.outside_city;
    const ok = await confirmAction({
      title: `Mark ${acct.account_number} ${sideOf(outside)}?`,
      message: `Its next statement will use the ${outside ? 'rates for outside the city' : 'regular rates'}. Statements already made do not change.${
        outside && outsideRatesMissing ? ' No outside rates are entered yet, so it cannot be billed from meter readings until they are.' : ''}`,
      confirmLabel: `Mark ${sideOf(outside)}`,
    });
    if (!ok) return;
    try {
      const saved = await api<UtilityAccount>(`/api/utilities/accounts/${acct.id}`, { method: 'PATCH', body: JSON.stringify({ outside_city: outside }) });
      setAccounts((list) => list.map((a) => (a.id === acct.id ? saved : a)));
      showToast(`${acct.account_number} is now ${sideOf(outside)}`, 'ok');
    } catch (err) {
      showToast((err as Thrown).message || 'Failed to change the account', 'error');
    }
  };

  return (
    <div className="stack-lg">
      <PageHeader
        headingRef={undefined}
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
          <input aria-label="Search account #, customer, meter ID, parcel, or address"
            className="field-lg"
            placeholder="Search account #, customer, meter ID, parcel, or address…"
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
          <select aria-label="Status Filter" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="inline-select">
            <option value="all">All Statuses ({accounts.length})</option>
            <option value="active">Active</option>
            <option value="pending">Pending Applications</option>
            <option value="closed">Closed / Transferred</option>
          </select>
          <select aria-label="Location Filter" value={sideFilter} onChange={(e) => setSideFilter(e.target.value)} className="inline-select">
            <option value="all">Inside and Outside</option>
            <option value="inside">Inside the city</option>
            <option value="outside">Outside the city</option>
          </select>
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
