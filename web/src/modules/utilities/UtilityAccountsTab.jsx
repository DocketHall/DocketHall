/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 */

import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { api, formatMoney } from '../../core/api.js';
import PageHeader from '../../core/PageHeader.jsx';
import DataTable from '../../core/DataTable.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { useToast } from '../../core/toast.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';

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
};

export default function UtilityAccountsTab() {
  const showToast = useToast();
  const [accounts, setAccounts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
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

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const list = await api('/api/utilities/accounts');
      setAccounts(Array.isArray(list) ? list : []);
      setLoadError('');
    } catch (err) {
      setLoadError(err.message || 'Could not load utility accounts');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const filtered = useMemo(() => {
    const ql = q.trim().toLowerCase();
    return accounts.filter((a) => {
      if (statusFilter !== 'all' && (a.status || 'active') !== statusFilter) return false;
      if (!ql) return true;
      const hay = `${a.account_number} ${a.customer_name} ${a.service_address} ${a.parcel_id} ${a.meter_id}`.toLowerCase();
      return hay.includes(ql);
    });
  }, [accounts, statusFilter, q]);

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
    <div style={{ display: 'grid', gap: '1rem' }}>
      <PageHeader
        title="Accounts & Transfers"
        subtitle="Manage customer accounts tied to water meters and parcels, approve new resident applications, and transfer meters when properties change hands."
        actions={(
          <button type="button" className="btn primary" aria-expanded={showNew} onClick={() => setShowNew((v) => !v)}>
            {showNew ? 'Cancel' : '+ New Utility Account'}
          </button>
        )}
      />
      <div className="card" style={{ padding: '1rem' }}>
        {showNew && (
          <form onSubmit={handleCreate} style={{ padding: '.85rem', borderRadius: '8px', background: '#f8fafc', border: '1px solid var(--cd-border)', marginBottom: '1rem' }}>
            <FormError error={createError} />
            <div className="row" style={{ marginBottom: '.55rem' }}>
              <label className="field" style={{ flex: 1 }}><span>Account # *</span><input name="account_number" required value={form.account_number} onChange={(e) => setForm({ ...form, account_number: e.target.value })} placeholder="e.g. 1042-01" /></label>
              <label className="field" style={{ flex: 1 }}><span>Customer / Resident Name *</span><input name="customer_name" required value={form.customer_name} onChange={(e) => setForm({ ...form, customer_name: e.target.value })} /></label>
              <label className="field" style={{ flex: 1 }}><span>Email</span><input name="customer_email" type="email" autoComplete="email" value={form.customer_email} onChange={(e) => setForm({ ...form, customer_email: e.target.value })} /></label>
            </div>
            <div className="row" style={{ marginBottom: '.55rem' }}>
              <label className="field" style={{ flex: 2 }}><span>Service Address *</span><input name="service_address" required value={form.service_address} onChange={(e) => setForm({ ...form, service_address: e.target.value })} /></label>
              <label className="field" style={{ flex: 1 }}><span>Water Meter ID</span><input name="meter_id" value={form.meter_id} onChange={(e) => setForm({ ...form, meter_id: e.target.value })} /></label>
              <label className="field" style={{ flex: 1 }}><span>Parcel ID</span><input name="parcel_id" value={form.parcel_id} onChange={(e) => setForm({ ...form, parcel_id: e.target.value })} /></label>
              <label className="field" style={{ flex: 1 }}><span>Starting Meter Read</span><input name="last_read_value" type="number" step="0.01" value={form.last_read_value} onChange={(e) => setForm({ ...form, last_read_value: e.target.value })} /></label>
            </div>
            <BusyButton type="submit" className="btn primary" busy={saving}>{saving ? 'Creating…' : 'Create Account'}</BusyButton>
          </form>
        )}

        <div className="row" style={{ marginBottom: '.75rem', gap: '.5rem', alignItems: 'center' }}>
          <input aria-label="Search account #, customer, meter ID, parcel, or address"
            style={{ flex: 1, minWidth: '220px' }}
            placeholder="Search account #, customer, meter ID, parcel, or address…"
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
          <select aria-label="Status Filter" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} style={{ width: 'auto' }}>
            <option value="all">All Statuses ({accounts.length})</option>
            <option value="active">Active</option>
            <option value="pending">Pending Applications</option>
            <option value="closed">Closed / Transferred</option>
          </select>
        </div>

        {loading ? (
          <LoadingSkeleton variant="table" label="Loading accounts…" />
        ) : loadError ? (
          <div className="error-msg" role="alert">
            {loadError} <button type="button" className="btn sm" onClick={load}>Try again</button>
          </div>
        ) : !filtered.length ? (
          <EmptyState>No utility accounts match your filter.</EmptyState>
        ) : (
          <div role="region" aria-label="Utility accounts" tabIndex={0} style={{ overflowX: 'auto' }}>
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
                      {a.customer_email && <div className="muted" style={{ fontSize: '.78rem' }}>{a.customer_email}</div>}
                    </td>
                    <td>{a.service_address || '—'}</td>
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
        <form onSubmit={handleTransfer} className="card" style={{ padding: '1rem', borderLeft: '4px solid #2563eb' }}>
          <FormError error={transferError} />
          <h2 style={{ marginTop: 0 }}>
            Transfer Service: {transferSource.service_address || transferSource.account_number} (Meter {transferSource.meter_id || '—'})
          </h2>
          <p className="muted" style={{ fontSize: '.85rem' }}>
            Closes outgoing account <code>{transferSource.account_number}</code> ({transferSource.customer_name}, balance {formatMoney(Number(transferSource.previous_balance || 0))}) and opens a new active account for the incoming resident.
          </p>
          <div className="row" style={{ marginBottom: '.6rem' }}>
            <label className="field" style={{ flex: 1 }}><span>New Resident Name *</span><input name="new_customer_name" required value={transferForm.new_customer_name} onChange={(e) => setTransferForm({ ...transferForm, new_customer_name: e.target.value })} /></label>
            <label className="field" style={{ flex: 1 }}><span>New Resident Email</span><input name="new_customer_email" type="email" autoComplete="email" value={transferForm.new_customer_email} onChange={(e) => setTransferForm({ ...transferForm, new_customer_email: e.target.value })} /></label>
            <label className="field" style={{ flex: 1 }}><span>New Account # (optional)</span><input name="new_account_number" value={transferForm.new_account_number} onChange={(e) => setTransferForm({ ...transferForm, new_account_number: e.target.value })} placeholder="Auto-generated if blank" /></label>
          </div>
          <div className="row" style={{ marginBottom: '.75rem' }}>
            <label className="field" style={{ flex: 1 }}><span>Final Meter Read</span><input name="final_read_value" type="number" step="0.01" value={transferForm.final_read_value} onChange={(e) => setTransferForm({ ...transferForm, final_read_value: e.target.value })} /></label>
            <label className="field" style={{ flex: 1 }}><span>Final Read Date</span><input name="final_read_date" type="date" value={transferForm.final_read_date} onChange={(e) => setTransferForm({ ...transferForm, final_read_date: e.target.value })} /></label>
            <label className="field" style={{ flex: 2 }}><span>Transfer Notes</span><input name="notes" value={transferForm.notes} onChange={(e) => setTransferForm({ ...transferForm, notes: e.target.value })} /></label>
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
