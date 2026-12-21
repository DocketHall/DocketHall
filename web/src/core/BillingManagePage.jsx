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
import { confirmAction } from './ConfirmDialog.jsx';
import { handleTabListKeyDown } from './a11y.js';
import ModalDialog from './ModalDialog.jsx';
import { api, formatDate } from './api.js';
import { useToast } from './toast.jsx';
import { useUrlTab } from './useUrlTab.js';
import Pagination, { usePagination } from './Pagination.jsx';

const BILLING_TABS = ['ledger', 'create', 'tools', 'reconciliation'];

const BILL_TYPE_LABELS = {
  utility: 'Utility Bill',
  citation: 'Municipal Citation',
  license: 'License Renewal',
  permit: 'Permit Fee',
  misc: 'Misc. Fee',
};

const EMPTY_FORM = {
  bill_type: 'utility',
  reference_number: '',
  account_number: '',
  payer_name: '',
  payer_email: '',
  service_address: '',
  description: '',
  amount_due: '',
  due_date: '',
  notes: '',
  gl_account_code: '',
};

export default function BillingManagePage({ fixedBillType = '', pageTitle = '', pageSubtitle = '', initialTab = '', hideTabs = false, sectionKey = 'billing' }) {
  const showToast = useToast();
  const [tab, setTab] = useUrlTab(sectionKey, BILLING_TABS, 'ledger', initialTab);
  const [bills, setBills] = useState([]);
  const pg = usePagination(bills, 25);
  const [loading, setLoading] = useState(true);
  const [typeFilter, setTypeFilter] = useState(fixedBillType || '');
  const [statusFilter, setStatusFilter] = useState('');
  const [q, setQ] = useState('');
  const [form, setForm] = useState({ ...EMPTY_FORM, bill_type: fixedBillType || 'utility' });
  const [lineItemsText, setLineItemsText] = useState('');
  const [saving, setSaving] = useState(false);
  const [sendImportEmails, setSendImportEmails] = useState(false);
  const [importing, setImporting] = useState(false);
  const [lateFeeFlat, setLateFeeFlat] = useState('10.00');
  const [lateFeeEmails, setLateFeeEmails] = useState(false);
  const [applyingLateFees, setApplyingLateFees] = useState(false);
  const [paymentBill, setPaymentBill] = useState(null);
  const [paymentMode, setPaymentMode] = useState('payment'); // 'payment' | 'refund'
  const [payAmount, setPayAmount] = useState('');
  const [payMethod, setPayMethod] = useState('check');
  const [payRef, setPayRef] = useState('');
  const [refundReason, setRefundReason] = useState('');
  const [recordingPayment, setRecordingPayment] = useState(false);
  const [recFrom, setRecFrom] = useState('');
  const [recTo, setRecTo] = useState('');
  const [recSummary, setRecSummary] = useState([]);
  const [recTotalRows, setRecTotalRows] = useState(0);
  const [recLoading, setRecLoading] = useState(false);
  const csvRef = useRef(null);

  const loadReconciliation = useCallback(async () => {
    setRecLoading(true);
    try {
      const p = new URLSearchParams();
      if (fixedBillType || typeFilter) p.set('bill_type', fixedBillType || typeFilter);
      if (statusFilter) p.set('payment_status', statusFilter);
      if (recFrom) p.set('date_from', recFrom);
      if (recTo) p.set('date_to', recTo);
      const qs = p.toString() ? `?${p.toString()}` : '';
      const res = await api(`/api/payments/reconciliation${qs}`);
      setRecSummary(res.summary || []);
      setRecTotalRows(res.total_rows || 0);
    } catch (err) {
      showToast(err.message || 'Failed to load reconciliation', 'error');
    } finally {
      setRecLoading(false);
    }
  }, [fixedBillType, typeFilter, statusFilter, recFrom, recTo, showToast]);

  useEffect(() => {
    if (tab === 'reconciliation') loadReconciliation();
  }, [tab, loadReconciliation]);

  const billsSeqRef = useRef(0);

  const loadBills = useCallback(async () => {
    const seq = ++billsSeqRef.current;
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (typeFilter) params.set('bill_type', typeFilter);
      if (statusFilter) params.set('payment_status', statusFilter);
      if (q.trim()) params.set('q', q.trim());
      const qs = params.toString() ? `?${params.toString()}` : '';
      const data = await api(`/api/payments/bills${qs}`);
      if (seq !== billsSeqRef.current) return;
      setBills(Array.isArray(data) ? data : []);
    } catch (err) {
      if (seq === billsSeqRef.current) {
        showToast(err.message || 'Failed to load bills', 'error');
      }
    } finally {
      if (seq === billsSeqRef.current) setLoading(false);
    }
  }, [typeFilter, statusFilter, q, showToast]);

  useEffect(() => {
    loadBills();
  }, [loadBills]);

  useEffect(() => {
    const onAiAction = () => {
      loadBills();
      if (tab === 'reconciliation') loadReconciliation();
    };
    window.addEventListener('dockethall:ai-action', onAiAction);
    return () => window.removeEventListener('dockethall:ai-action', onAiAction);
  }, [loadBills, loadReconciliation, tab]);

  const handleCreate = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      const line_items = lineItemsText
        .split('\n')
        .map(l => l.trim())
        .filter(Boolean)
        .map(line => {
          const idx = line.lastIndexOf(':');
          if (idx > 0) {
            return { label: line.slice(0, idx).trim(), amount: line.slice(idx + 1).trim() };
          }
          return { label: line, amount: '' };
        });
      const created = await api('/api/payments/bills', {
        method: 'POST',
        body: JSON.stringify({ ...form, line_items }),
      });
      showToast(`Created ${created.reference_number}`, 'ok');
      setForm({ ...EMPTY_FORM, bill_type: fixedBillType || 'utility' });
      setLineItemsText('');
      setTab('ledger');
      await loadBills();
    } catch (err) {
      showToast(err.message || 'Failed to create bill', 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleImportCsv = async (e) => {
    e.preventDefault();
    const file = csvRef.current?.files?.[0];
    if (!file) return;
    setImporting(true);
    try {
      const fd = new FormData();
      fd.append('file', file);
      fd.append('send_emails', String(sendImportEmails));
      const res = await api('/api/payments/bills/import-csv', { method: 'POST', body: fd });
      showToast(`Imported CSV: ${res.created} created, ${res.updated} updated, ${res.emailed} emailed`, 'ok');
      if (csvRef.current) csvRef.current.value = '';
      await loadBills();
    } catch (err) {
      showToast(err.message || 'CSV import failed', 'error');
    } finally {
      setImporting(false);
    }
  };

  const handleApplyLateFees = async () => {
    setApplyingLateFees(true);
    try {
      const res = await api('/api/payments/bills/apply-late-fees', {
        method: 'POST',
        body: JSON.stringify({ flat_fee: lateFeeFlat, send_emails: lateFeeEmails }),
      });
      showToast(`Applied late fees to ${res.applied} overdue bill(s) (${res.emailed} emailed)`, 'ok');
      await loadBills();
    } catch (err) {
      showToast(err.message || 'Failed to apply late fees', 'error');
    } finally {
      setApplyingLateFees(false);
    }
  };

  const handleRecordPayment = (bill, mode = 'payment') => {
    setPaymentMode(mode);
    setPaymentBill(bill);
    const defaultAmt = mode === 'refund' ? (bill.amount_paid || bill.amount_due || '') : (bill.amount_due || '');
    setPayAmount(defaultAmt.replace('$', ''));
    setPayMethod('check');
    setPayRef('');
    setRefundReason('');
  };

  const submitRecordPayment = async (e) => {
    e.preventDefault();
    if (!paymentBill || !payAmount.trim()) return;
    setRecordingPayment(true);
    try {
      const isRefund = paymentMode === 'refund';
      const endpoint = isRefund
        ? `/api/payments/bills/${paymentBill.id}/refund`
        : `/api/payments/bills/${paymentBill.id}/record-payment`;
      const payload = isRefund
        ? {
            refund_amount: payAmount.trim(),
            refund_method: payMethod,
            refund_ref: payRef.trim(),
            reason: refundReason.trim(),
          }
        : {
            payment_amount: payAmount.trim(),
            payment_method: payMethod,
            payment_ref: payRef.trim(),
          };
      await api(endpoint, { method: 'POST', body: JSON.stringify(payload) });
      showToast(
        `${isRefund ? 'Recorded refund' : 'Recorded payment'} on ${paymentBill.reference_number}`,
        'ok',
      );
      setPaymentBill(null);
      await loadBills();
    } catch (err) {
      showToast(err.message || 'Failed to save transaction', 'error');
    } finally {
      setRecordingPayment(false);
    }
  };

  const handleSetStatus = async (bill, payment_status) => {
    try {
      await api(`/api/payments/bills/${bill.id}`, {
        method: 'PATCH',
        body: JSON.stringify({
          payment_status,
          payment_method: payment_status === 'paid' ? 'cash_or_check' : '',
        }),
      });
      showToast(`${bill.reference_number} marked ${payment_status}`, 'ok');
      await loadBills();
    } catch (err) {
      showToast(err.message || 'Failed to update status', 'error');
    }
  };

  const handleDelete = async (bill) => {
    if (!(await confirmAction(`Delete ${bill.reference_number}?`))) return;
    try {
      await api(`/api/payments/bills/${bill.id}`, { method: 'DELETE' });
      showToast(`Deleted ${bill.reference_number}`, 'ok');
      await loadBills();
    } catch (err) {
      showToast(err.message || 'Failed to delete bill', 'error');
    }
  };

  return (
    <section id="section-billing">
      <div style={{ marginBottom: '.85rem' }}>
        <h1 style={{ margin: 0 }}>{pageTitle || 'Utility Bills, Citations & Misc. Fees'}</h1>
        <p className="muted" style={{ margin: '.25rem 0 0' }}>
          {pageSubtitle || <>Manage utility statements, municipal citations, batch CSV imports, late-fee aging, and PDF invoices for <code>/#pay</code>.</>}
        </p>
      </div>

      {!hideTabs && (
        <div className="tabs" role="tablist" aria-label="Billing sections" onKeyDown={handleTabListKeyDown}>
          <button role="tab" aria-selected={tab === 'ledger'} tabIndex={tab === 'ledger' ? 0 : -1} type="button" className={`btn sm${tab === 'ledger' ? ' active' : ''}`} onClick={() => setTab('ledger')}>
            Bills &amp; Ledger ({bills.length})
          </button>
          {fixedBillType !== 'utility' && (
            <button role="tab" aria-selected={tab === 'create'} tabIndex={tab === 'create' ? 0 : -1} type="button" className={`btn sm${tab === 'create' ? ' active' : ''}`} onClick={() => setTab('create')}>
              + Create Bill / Fee
            </button>
          )}
          <button role="tab" aria-selected={tab === 'tools'} tabIndex={tab === 'tools' ? 0 : -1} type="button" className={`btn sm${tab === 'tools' ? ' active' : ''}`} onClick={() => setTab('tools')}>
            {fixedBillType === 'utility' ? 'Late Fees' : 'CSV Import & Late Fees'}
          </button>
          <button role="tab" aria-selected={tab === 'reconciliation'} tabIndex={tab === 'reconciliation' ? 0 : -1} type="button" className={`btn sm${tab === 'reconciliation' ? ' active' : ''}`} onClick={() => setTab('reconciliation')}>
            GL &amp; Reconciliation
          </button>
        </div>
      )}

      {tab === 'reconciliation' && (
        <div className="card" style={{ display: 'grid', gap: '.85rem' }}>
          <div className="between" style={{ flexWrap: 'wrap', gap: '.65rem' }}>
            <div>
              <h2 style={{ margin: 0 }}>GL Account Summary &amp; Accounting Export</h2>
              <p className="muted" style={{ margin: '.2rem 0 0', fontSize: '.86rem' }}>
                Reconcile billed vs. collected revenue by General Ledger code and export batch CSVs ({recTotalRows} matching records).
              </p>
            </div>
            <div className="actions" style={{ flexWrap: 'wrap' }}>
              <input type="date" aria-label="From date" value={recFrom} onChange={e => setRecFrom(e.target.value)} style={{ width: 'auto' }} />
              <input type="date" aria-label="To date" value={recTo} onChange={e => setRecTo(e.target.value)} style={{ width: 'auto' }} />
              <a
                className="btn sm primary"
                href={`/api/payments/reconciliation.csv?${new URLSearchParams({
                  ...(fixedBillType || typeFilter ? { bill_type: fixedBillType || typeFilter } : {}),
                  ...(statusFilter ? { payment_status: statusFilter } : {}),
                  ...(recFrom ? { date_from: recFrom } : {}),
                  ...(recTo ? { date_to: recTo } : {}),
                }).toString()}`}
                download="dockethall-gl-reconciliation.csv"
              >
                Export Reconciliation CSV
              </a>
            </div>
          </div>
          {recLoading ? (
            <p className="muted" style={{ margin: 0 }}>Calculating GL totals…</p>
          ) : !recSummary.length ? (
            <p className="muted" style={{ margin: 0 }}>No billing records match the selected filters.</p>
          ) : (
            <div role="region" tabIndex={0} aria-label="GL account reconciliation summary" style={{ overflowX: 'auto' }}>
            <table aria-label="GL account reconciliation summary">
              <thead>
                <tr>
                  <th scope="col">GL Account Code</th>
                  <th scope="col">Bills</th>
                  <th scope="col">Total Billed</th>
                  <th scope="col">Collected</th>
                  <th scope="col">Outstanding</th>
                </tr>
              </thead>
              <tbody>
                {recSummary.map(row => (
                  <tr key={row.gl_account_code}>
                    <td><code>{row.gl_account_code}</code></td>
                    <td>{row.count}</td>
                    <td>{row.billed}</td>
                    <td><strong>{row.collected}</strong></td>
                    <td>{row.outstanding}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            </div>
          )}
        </div>
      )}

      {tab === 'tools' && (
        <div className="card" style={{ display: 'grid', gap: '1rem' }}>
          {fixedBillType !== 'utility' && (
            <form onSubmit={handleImportCsv} className="row" style={{ alignItems: 'flex-end', gap: '.65rem', flexWrap: 'wrap' }}>
              <div className="field" style={{ flex: 1, minWidth: 240 }}>
                <label htmlFor="bill-csv-file">Batch Import Utility Bills / Citations (.csv)</label>
                <input id="bill-csv-file" ref={csvRef} type="file" accept=".csv" required />
              </div>
              <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem', paddingBottom: '.45rem' }}>
                <input type="checkbox" checked={sendImportEmails} onChange={e => setSendImportEmails(e.target.checked)} />
                Email notices
              </label>
              <a className="btn sm" href="/api/payments/bills/import-template.csv" download="dockethall-bills-import-template.csv">
                Download Template CSV
              </a>
              <button type="submit" className="btn sm primary" disabled={importing}>
                {importing ? 'Importing…' : 'Import CSV'}
              </button>
            </form>
          )}

          <div className="row" style={fixedBillType !== 'utility' ? { alignItems: 'flex-end', gap: '.65rem', flexWrap: 'wrap', borderTop: '1px solid #e2e8f0', paddingTop: '.85rem' } : { alignItems: 'flex-end', gap: '.65rem', flexWrap: 'wrap' }}>
            <div className="field" style={{ maxWidth: 200 }}>
              <label htmlFor="late-fee-flat">Overdue Late Fee ($)</label>
              <input id="late-fee-flat" value={lateFeeFlat} onChange={e => setLateFeeFlat(e.target.value)} />
            </div>
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem', paddingBottom: '.45rem' }}>
              <input type="checkbox" checked={lateFeeEmails} onChange={e => setLateFeeEmails(e.target.checked)} />
              Email past-due notices
            </label>
            <button type="button" className="btn sm" onClick={handleApplyLateFees} disabled={applyingLateFees}>
              {applyingLateFees ? 'Applying…' : 'Apply Late Fees to Overdue Bills'}
            </button>
          </div>
        </div>
      )}

      {tab === 'create' && (
        <div className="card">
          <h2 style={{ marginTop: 0 }}>Create Bill, Citation, or Fee</h2>
          <form onSubmit={handleCreate}>
            <div className="row" style={{ marginBottom: '.75rem' }}>
              <div className="field" style={{ flex: 1, minWidth: 160 }}>
                <label htmlFor="bill-type">Type *</label>
                <select aria-required="true" id="bill-type" value={form.bill_type} onChange={e => setForm(f => ({ ...f, bill_type: e.target.value }))}>
                  <option value="utility">Utility Bill (Water / Sewer / Trash)</option>
                  <option value="citation">Municipal / Parking Citation</option>
                  <option value="license">License Renewal (Pet / Business)</option>
                  <option value="misc">Misc. City Fee</option>
                </select>
              </div>
              <div className="field" style={{ flex: 1, minWidth: 160 }}>
                <label htmlFor="bill-ref">Reference / Citation # (optional)</label>
                <input id="bill-ref" placeholder="Auto-generated if blank" value={form.reference_number} onChange={e => setForm(f => ({ ...f, reference_number: e.target.value }))} />
              </div>
              <div className="field" style={{ flex: 1, minWidth: 160 }}>
                <label htmlFor="bill-acct">Utility Account # (optional)</label>
                <input id="bill-acct" placeholder="e.g. ACCT-1042" value={form.account_number} onChange={e => setForm(f => ({ ...f, account_number: e.target.value }))} />
              </div>
              <div className="field" style={{ flex: 1, minWidth: 150 }}>
                <label htmlFor="bill-gl">GL Account Code</label>
                <input id="bill-gl" placeholder="e.g. 601-43200" value={form.gl_account_code} onChange={e => setForm(f => ({ ...f, gl_account_code: e.target.value }))} />
              </div>
            </div>
            <div className="row" style={{ marginBottom: '.75rem' }}>
              <div className="field" style={{ flex: 1, minWidth: 160 }}>
                <label htmlFor="bill-amt">Total Amount Due *</label>
                <input id="bill-amt" required placeholder="e.g. $65.00" value={form.amount_due} onChange={e => setForm(f => ({ ...f, amount_due: e.target.value }))} />
              </div>
              <div className="field" style={{ flex: 1, minWidth: 150 }}>
                <label htmlFor="bill-due">Due Date</label>
                <input id="bill-due" type="date" value={form.due_date} onChange={e => setForm(f => ({ ...f, due_date: e.target.value }))} />
              </div>
              <div className="field" style={{ flex: 2, minWidth: 200 }}>
                <label htmlFor="bill-desc">Description</label>
                <input id="bill-desc" placeholder="e.g. November Water/Sewer Statement" value={form.description} onChange={e => setForm(f => ({ ...f, description: e.target.value }))} />
              </div>
            </div>
            <div className="row" style={{ marginBottom: '.75rem' }}>
              <div className="field" style={{ flex: 1, minWidth: 160 }}>
                <label htmlFor="bill-name">Payer Name</label>
                <input id="bill-name" value={form.payer_name} onChange={e => setForm(f => ({ ...f, payer_name: e.target.value }))} />
              </div>
              <div className="field" style={{ flex: 1, minWidth: 180 }}>
                <label htmlFor="bill-email">Payer Email (links to My Account)</label>
                <input id="bill-email" type="email" autoComplete="email" value={form.payer_email} onChange={e => setForm(f => ({ ...f, payer_email: e.target.value }))} />
              </div>
              <div className="field" style={{ flex: 1, minWidth: 180 }}>
                <label htmlFor="bill-addr">Service / Property Address</label>
                <input id="bill-addr" value={form.service_address} onChange={e => setForm(f => ({ ...f, service_address: e.target.value }))} />
              </div>
            </div>
            <div className="field" style={{ marginBottom: '.75rem' }}>
              <label htmlFor="bill-lines">Line Items (optional, one per line as <code>Label: $Amount</code>)</label>
              <textarea
                id="bill-lines"
                rows={2}
                placeholder={'Water Base & Usage: $42.00\nSewer Service: $23.00'}
                value={lineItemsText}
                onChange={e => setLineItemsText(e.target.value)}
              />
            </div>
            <button type="submit" className="btn primary" disabled={saving}>
              {saving ? 'Saving…' : 'Create Bill / Citation'}
            </button>
          </form>
        </div>
      )}

      {tab === 'ledger' && (
      <div className="card">
        <div className="row" style={{ marginBottom: '.85rem' }}>
          <input
            aria-label="Search bills and citations"
            placeholder="Search reference #, account #, payer, address…"
            value={q}
            onChange={e => setQ(e.target.value)}
            style={{ flex: 2, minWidth: 220 }}
          />
          {!fixedBillType && (
            <select aria-label="Filter by bill type" value={typeFilter} onChange={e => setTypeFilter(e.target.value)} style={{ width: 'auto' }}>
              <option value="">All Types</option>
              {Object.entries(BILL_TYPE_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          )}
          <select aria-label="Filter by payment status" value={statusFilter} onChange={e => setStatusFilter(e.target.value)} style={{ width: 'auto' }}>
            <option value="">All Statuses</option>
            <option value="unpaid">Unpaid</option>
            <option value="paid">Paid</option>
            <option value="waived">Waived</option>
          </select>
        </div>

        {loading ? (
          <p className="muted">Loading bills…</p>
        ) : bills.length === 0 ? (
          <p className="muted">No utility bills, citations, or fees found.</p>
        ) : (
          <>
          <div role="region" aria-label="Bills and ledger" tabIndex={0} style={{ overflowX: 'auto' }}>
            <table aria-label="Bills and ledger">
              <thead>
                <tr>
                  <th scope="col">Reference #</th>
                  <th scope="col">Type / Account</th>
                  <th scope="col">Payer &amp; Address</th>
                  <th scope="col">Description</th>
                  <th scope="col">Amount</th>
                  <th scope="col">Due</th>
                  <th scope="col">Status</th>
                  <th scope="col">Actions</th>
                </tr>
              </thead>
              <tbody>
                {pg.pageItems.map(b => (
                  <tr key={b.id}>
                    <td>
                      <strong>{b.reference_number}</strong>
                      {b.late_fee_applied && <div><span className="badge draft">Late Fee</span></div>}
                      {b.dispute_status === 'contested' && <div><span className="badge draft">Contested</span></div>}
                    </td>
                    <td>
                      <div>{BILL_TYPE_LABELS[b.bill_type] || b.bill_type}</div>
                      {b.account_number && <div className="muted" style={{ fontSize: '.78rem' }}>Acct: {b.account_number}</div>}
                      {b.gl_account_code && <div className="muted" style={{ fontSize: '.78rem' }}>GL: <code>{b.gl_account_code}</code></div>}
                    </td>
                    <td>
                      <div>{b.payer_name || '—'}</div>
                      <div className="muted" style={{ fontSize: '.78rem' }}>{b.service_address || b.payer_email || ''}</div>
                    </td>
                    <td>{b.description || '—'}</td>
                    <td>
                      <strong>{b.amount_due}</strong>
                      {b.amount_paid && <div className="muted" style={{ fontSize: '.78rem' }}>Paid: {b.amount_paid}</div>}
                    </td>
                    <td>{b.due_date ? formatDate(b.due_date) : '—'}</td>
                    <td>
                      <span className={`badge ${b.payment_status === 'paid' ? 'active' : (b.payment_status === 'waived' || b.payment_status === 'partial' ? 'draft' : 'disabled')}`}>
                        {b.payment_status}
                      </span>
                    </td>
                    <td>
                      <div className="actions">
                        <a className="btn sm" aria-label={`PDF receipt for bill ${b.reference_number} (opens in new tab)`} href={`/api/payments/bills/${b.id}/receipt.pdf`} target="_blank" rel="noreferrer">
                          PDF
                        <span className="sr-only"> (opens in new tab)</span></a>
                        {b.payment_status !== 'paid' && (
                          <>
                            <button type="button" className="btn sm" aria-label={`Record Payment for bill ${b.reference_number}`} onClick={() => handleRecordPayment(b, 'payment')}>
                              Payment
                            </button>
                            <button type="button" className="btn sm" aria-label={`Mark Paid for bill ${b.reference_number}`} onClick={() => handleSetStatus(b, 'paid')}>
                              Mark Paid
                            </button>
                          </>
                        )}
                        {(b.payment_status === 'paid' || b.payment_status === 'partial') && (
                          <button type="button" className="btn sm" aria-label={`Refund bill ${b.reference_number}`} onClick={() => handleRecordPayment(b, 'refund')}>
                            Refund
                          </button>
                        )}
                        {b.payment_status === 'unpaid' && (
                          <button type="button" className="btn sm" aria-label={`Waive bill ${b.reference_number}`} onClick={() => handleSetStatus(b, 'waived')}>
                            Waive
                          </button>
                        )}
                        <button type="button" className="btn sm danger" aria-label={`Delete bill ${b.reference_number}`} onClick={() => handleDelete(b)}>
                          Delete
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pagination
            page={pg.page}
            totalPages={pg.totalPages}
            totalItems={pg.totalItems}
            pageSize={pg.pageSize}
            onPageChange={pg.setPage}
            onPageSizeChange={pg.setPageSize}
          />
          </>
        )}
      </div>
      )}

      {paymentBill && (
        <ModalDialog
          ariaLabelledBy="record-payment-title"
          onClose={() => { if (!recordingPayment) setPaymentBill(null); }}
          style={{
            position: 'fixed', inset: 0, background: 'rgba(15, 23, 42, 0.45)',
            display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '1rem', zIndex: 1000,
          }}
        >
          <div className="card" style={{ width: '100%', maxWidth: '440px', margin: 0 }}>
            <h2 id="record-payment-title" style={{ marginTop: 0 }}>
              {paymentMode === 'refund' ? 'Record Refund' : 'Record Payment'} — {paymentBill.reference_number}
            </h2>
            <p className="muted" style={{ marginTop: 0, fontSize: '.88rem' }}>
              Amount Due: <strong>{paymentBill.amount_due}</strong>
              {paymentBill.amount_paid ? ` · Paid: ${paymentBill.amount_paid}` : ''}
            </p>
            <form onSubmit={submitRecordPayment} style={{ display: 'grid', gap: '.75rem' }}>
              <div className="field">
                <label htmlFor="pay-modal-amount">{paymentMode === 'refund' ? 'Refund Amount *' : 'Payment Amount *'}</label>
                <input id="pay-modal-amount" required value={payAmount} onChange={(e) => setPayAmount(e.target.value)} placeholder="e.g. 75.00" />
              </div>
              <div className="field">
                <label htmlFor="pay-modal-method">Method</label>
                <select id="pay-modal-method" value={payMethod} onChange={(e) => setPayMethod(e.target.value)}>
                  <option value="check">Check</option>
                  <option value="cash">Cash</option>
                  <option value="ach">ACH / Bank Transfer</option>
                  <option value="card">Card</option>
                </select>
              </div>
              <div className="field">
                <label htmlFor="pay-modal-ref">Check # or Receipt Reference (optional)</label>
                <input id="pay-modal-ref" value={payRef} onChange={(e) => setPayRef(e.target.value)} placeholder="e.g. CHK-1042" />
              </div>
              {paymentMode === 'refund' && (
                <div className="field">
                  <label htmlFor="pay-modal-reason">Refund Reason (optional)</label>
                  <input id="pay-modal-reason" value={refundReason} onChange={(e) => setRefundReason(e.target.value)} placeholder="e.g. Overpayment / Cancelled permit" />
                </div>
              )}
              <div className="actions" style={{ justifyContent: 'flex-end', marginTop: '.25rem' }}>
                <button type="button" className="btn" disabled={recordingPayment} onClick={() => setPaymentBill(null)}>Cancel</button>
                <button type="submit" className="btn primary" disabled={recordingPayment}>
                  {recordingPayment ? 'Saving…' : (paymentMode === 'refund' ? 'Record Refund' : 'Record Payment')}
                </button>
              </div>
            </form>
          </div>
        </ModalDialog>
      )}
    </section>
  );
}
