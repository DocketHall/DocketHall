/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 */

import React, { useCallback, useMemo, useState } from 'react';
import { api, formatMoney } from '../../core/api.js';
import PageHeader from '../../core/PageHeader.jsx';
import DataTable from '../../core/DataTable.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { useToast } from '../../core/toast.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import Field from '../../core/Field.jsx';
import FormError from '../../core/FormError.jsx';
import { useLoad } from '../../core/useLoad.js';
import { fetchAllPages } from '../../core/fetchAllPages.js';

const EMPTY_ACCT = {
  account_number: '',
  customer_name: '',
  customer_email: '',
  service_address: '',
  parcel_id: '',
  meter_id: '',
  mailing_address_line1: '',
  mailing_city: '',
  mailing_state: '',
  mailing_zip: '',
  last_read_value: '0',
  outside_city: false,
};

const sideOf = (outside) => (outside ? 'outside the city' : 'inside the city');

export default function UtilityAccountsTab({ outsideRatesMissing = false }) {
  const showToast = useToast();
  const [accounts, setAccounts] = useState([]);
  const [statusFilter, setStatusFilter] = useState('all');
  const [sideFilter, setSideFilter] = useState('all');
  const [q, setQ] = useState('');
  const [showNew, setShowNew] = useState(false);
  const [form, setForm] = useState(EMPTY_ACCT);
  const [saving, setSaving] = useState(false);

  const [transferSource, setTransferSource] = useState(null);
  const [transferForm, setTransferForm] = useState({
    new_customer_name: '',
    new_customer_email: '',
    new_account_number: '',
    final_read_value: '',
    final_read_date: '',
    notes: '',
  });
  const [transferring, setTransferring] = useState(false);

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

  const [createError, setCreateError] = useState(null);
  const handleCreate = async (e) => {
    e.preventDefault();
    setCreateError(null);
    setSaving(true);
    try {
      await api('/api/utilities/accounts', {
        method: 'POST',
        body: JSON.stringify({
          ...form,
          last_read_value: Number(form.last_read_value || 0),
        }),
      });
      showToast('Utility account created', 'ok');
      setForm(EMPTY_ACCT);
      setShowNew(false);
      await load();
    } catch (err) {
      setCreateError(err);
    } finally {
      setSaving(false);
    }
  };

  const handleApprove = async (acct) => {
    const url = `/api/utilities/accounts/${acct.id}/approve`;
    try {
      try {
        await api(url, { method: 'POST' });
      } catch (err) {
        const unpaid = /unpaid balance/i.test(err.message || '');
        if (err?.status !== 409 || !(unpaid || /will close active account/i.test(err.message || ''))) throw err;
        const ok = await confirmAction({
          title: 'Close the prior account?',
          message: err.message,
          confirmLabel: 'Close it and approve',
          danger: true,
        });
        if (!ok) return;
        await api(`${url}?${unpaid ? 'force_close_with_balance' : 'confirm_close_existing'}=true`, { method: 'POST' });
      }
      showToast(`Approved ${acct.account_number}`, 'ok');
      await load();
    } catch (err) {
      showToast(err.message || 'Failed to approve application', 'error');
    }
  };

  const handleSide = async (acct) => {
    const outside = !acct.outside_city;
    const ok = await confirmAction({
      title: `Mark ${acct.account_number} ${sideOf(outside)}?`,
      message: `Its next statement will use the ${outside ? 'rates for outside the city' : 'regular rates'}. Statements already made do not change.${
        outside && outsideRatesMissing ? ' No outside rates are entered yet, so it cannot be billed from meter readings until they are.' : ''}`,
      confirmLabel: `Mark ${sideOf(outside)}`,
    });
    if (!ok) return;
    try {
      const saved = await api(`/api/utilities/accounts/${acct.id}`, { method: 'PATCH', body: JSON.stringify({ outside_city: outside }) });
      setAccounts((list) => list.map((a) => (a.id === acct.id ? saved : a)));
      showToast(`${acct.account_number} is now ${sideOf(outside)}`, 'ok');
    } catch (err) {
      showToast(err.message || 'Failed to change the account', 'error');
    }
  };

  const [transferError, setTransferError] = useState(null);
  const handleTransfer = async (e) => {
    e.preventDefault();
    setTransferError(null);
    if (!transferSource) return;
    setTransferring(true);
    try {
      const res = await api(`/api/utilities/accounts/${transferSource.id}/transfer`, {
        method: 'POST',
        body: JSON.stringify({
          new_customer_name: transferForm.new_customer_name.trim(),
          new_customer_email: transferForm.new_customer_email.trim(),
          new_account_number: transferForm.new_account_number.trim(),
          final_read_value: transferForm.final_read_value !== '' ? Number(transferForm.final_read_value) : null,
          final_read_date: transferForm.final_read_date.trim(),
          notes: transferForm.notes.trim(),
        }),
      });
      showToast(`Transferred meter to ${res.new_account.account_number}`, 'ok');
      setTransferSource(null);
      await load();
    } catch (err) {
      setTransferError(err);
    } finally {
      setTransferring(false);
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
        {showNew && (
          <form onSubmit={handleCreate} className="surface gap-below boxed-pad">
            <FormError error={createError} />
            <div className="row gap-below-sm">
              <label className="field field-grow"><span>Account # *</span><input name="account_number" required value={form.account_number} onChange={(e) => setForm({ ...form, account_number: e.target.value })} placeholder="e.g. 1042-01" /></label>
              <label className="field field-grow"><span>Customer / Resident Name *</span><input name="customer_name" required value={form.customer_name} onChange={(e) => setForm({ ...form, customer_name: e.target.value })} /></label>
              <label className="field field-grow"><span>Email</span><input name="customer_email" type="email" autoComplete="email" value={form.customer_email} onChange={(e) => setForm({ ...form, customer_email: e.target.value })} /></label>
            </div>
            <div className="row gap-below-sm">
              <label className="field field-wide"><span>Service Address *</span><input name="service_address" required value={form.service_address} onChange={(e) => setForm({ ...form, service_address: e.target.value })} /></label>
              <label className="field field-grow"><span>Water Meter ID</span><input name="meter_id" value={form.meter_id} onChange={(e) => setForm({ ...form, meter_id: e.target.value })} /></label>
              <label className="field field-grow"><span>Parcel ID</span><input name="parcel_id" value={form.parcel_id} onChange={(e) => setForm({ ...form, parcel_id: e.target.value })} /></label>
              <label className="field field-grow"><span>Starting Meter Read</span><input name="last_read_value" type="number" step="0.01" value={form.last_read_value} onChange={(e) => setForm({ ...form, last_read_value: e.target.value })} /></label>
            </div>
            <Field label="Service Location" className="form-block" hint="Accounts outside the city are billed at the outside rates.">
              <select name="outside_city" value={String(form.outside_city)} onChange={(e) => setForm({ ...form, outside_city: e.target.value === 'true' })}>
                <option value="false">Inside the city</option>
                <option value="true">Outside the city</option>
              </select>
            </Field>
            <BusyButton type="submit" className="btn primary" busy={saving}>{saving ? 'Creating…' : 'Create Account'}</BusyButton>
          </form>
        )}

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
          <div className="error-msg" role="alert">
            {loadError} <button type="button" className="btn sm" onClick={load}>Try again</button>
          </div>
        ) : !filtered.length ? (
          <EmptyState>No utility accounts match your filter.</EmptyState>
        ) : (
          <div role="region" aria-label="Utility accounts" tabIndex={0} className="scroll-x">
            <DataTable aria-label="Utility accounts">
              <thead>
                <tr>
                  <th scope="col">Account #</th>
                  <th scope="col">Resident / Customer</th>
                  <th scope="col">Service Address</th>
                  <th scope="col">Meter ID</th>
                  <th scope="col">Parcel ID</th>
                  <th scope="col">Status</th>
                  <th scope="col">Balance</th>
                  <th scope="col">Actions</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((a) => (
                  <tr key={a.id}>
                    <td><code>{a.account_number}</code></td>
                    <td>
                      <div>{a.customer_name}</div>
                      {a.customer_email && <div className="muted small-text">{a.customer_email}</div>}
                    </td>
                    <td>
                      {a.service_address || '—'}
                      {a.outside_city && <> <span className="badge neutral">Outside the city</span></>}
                    </td>
                    <td>{a.meter_id || '—'}</td>
                    <td>{a.parcel_id || '—'}</td>
                    <td>
                      <span className={`badge ${a.status === 'active' ? 'active' : a.status === 'pending' ? 'draft' : 'disabled'}`}>
                        {a.status || 'active'}
                      </span>
                    </td>
                    <td><strong>{formatMoney(Number(a.previous_balance || 0))}</strong></td>
                    <td>
                      <div className="actions">
                        {a.status === 'pending' && (
                          <button type="button" className="btn sm primary" aria-label={`Approve utility account ${a.account_number}`} onClick={() => handleApprove(a)}>
                            Approve
                          </button>
                        )}
                        {a.status === 'active' && (
                          <button
                            type="button"
                            className="btn sm"
                            aria-label={`Transfer utility account ${a.account_number}`}
                            onClick={() => {
                              setTransferSource(a);
                              setTransferForm({
                                new_customer_name: '',
                                new_customer_email: '',
                                new_account_number: '',
                                final_read_value: String(a.last_read_value ?? ''),
                                final_read_date: '',
                                notes: '',
                              });
                            }}
                          >
                            Transfer
                          </button>
                        )}
                        <button type="button" className="btn sm" aria-label={`Mark ${sideOf(!a.outside_city)}: utility account ${a.account_number}`} onClick={() => handleSide(a)}>
                          {a.outside_city ? 'Mark inside the city' : 'Mark outside the city'}
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </DataTable>
          </div>
        )}
      </div>

      {transferSource && (
        <form onSubmit={handleTransfer} className="card svc-highlight">
          <FormError error={transferError} />
          <h2>
            Transfer Service: {transferSource.service_address || transferSource.account_number} (Meter {transferSource.meter_id || '—'})
          </h2>
          <p className="muted small-text">
            Closes outgoing account <code>{transferSource.account_number}</code> ({transferSource.customer_name}, balance {formatMoney(Number(transferSource.previous_balance || 0))}) and opens a new active account for the incoming resident.
          </p>
          <div className="row gap-below-sm">
            <label className="field field-grow"><span>New Resident Name *</span><input name="new_customer_name" required value={transferForm.new_customer_name} onChange={(e) => setTransferForm({ ...transferForm, new_customer_name: e.target.value })} /></label>
            <label className="field field-grow"><span>New Resident Email</span><input name="new_customer_email" type="email" autoComplete="email" value={transferForm.new_customer_email} onChange={(e) => setTransferForm({ ...transferForm, new_customer_email: e.target.value })} /></label>
            <label className="field field-grow"><span>New Account # (optional)</span><input name="new_account_number" value={transferForm.new_account_number} onChange={(e) => setTransferForm({ ...transferForm, new_account_number: e.target.value })} placeholder="Auto-generated if blank" /></label>
          </div>
          <div className="row gap-below">
            <label className="field field-grow"><span>Final Meter Read</span><input name="final_read_value" type="number" step="0.01" value={transferForm.final_read_value} onChange={(e) => setTransferForm({ ...transferForm, final_read_value: e.target.value })} /></label>
            <label className="field field-grow"><span>Final Read Date</span><input name="final_read_date" type="date" value={transferForm.final_read_date} onChange={(e) => setTransferForm({ ...transferForm, final_read_date: e.target.value })} /></label>
            <label className="field field-wide"><span>Transfer Notes</span><input name="notes" value={transferForm.notes} onChange={(e) => setTransferForm({ ...transferForm, notes: e.target.value })} /></label>
          </div>
          <div className="actions">
            <BusyButton type="submit" className="btn primary" busy={transferring}>{transferring ? 'Transferring…' : 'Complete Account Transfer'}</BusyButton>
            <button type="button" className="btn" onClick={() => setTransferSource(null)}>Cancel</button>
          </div>
        </form>
      )}
    </div>
  );
}
