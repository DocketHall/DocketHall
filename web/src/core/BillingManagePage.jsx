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

import React, { useMemo, useCallback, useEffect, useRef, useState } from 'react';
import { useFeature } from './features.js';
import { confirmAction, useConfirmDialog } from './ConfirmDialog.jsx';
import ModalHeader from './ModalHeader.jsx';
import DataTable from './DataTable.jsx';
import LoadingSkeleton from './LoadingSkeleton.jsx';
import EmptyState from './EmptyState.jsx';
import StatusBadge from './StatusBadge.jsx';
import { handleTabListKeyDown, tabAttrs, tabPanelAttrs } from './a11y.js';
import ModalDialog from './ModalDialog.jsx';
import { api, formatDateOnly } from './api.js';
import { BILL_STATUS_LABELS, OPEN_BILL_STATUSES, amountToCents, centsToAmount, postPayment, remainingCents } from './billPayments.js';
import ImportErrors from './ImportErrors.jsx';
import UnappliedPaymentsCard from './UnappliedPaymentsCard.jsx';
import { useToast } from './toast.jsx';
import { useUrlTab } from './useUrlTab.js';
import ActionMenu from './ActionMenu.jsx';
import Pagination, { usePagination } from './Pagination.jsx';
import BusyButton from './BusyButton.jsx';
import FormError from './FormError.jsx';
import RequiredMark from './RequiredMark.jsx';
import { usePageTitle } from './pageTitle.js';

const BILLING_TABS = ['ledger', 'create', 'tools', 'reconciliation'];

const BILL_TYPE_LABELS = {
  utility: 'Utility Bill',
  citation: 'Municipal Citation',
  license: 'License Renewal',
  misc: 'Misc. Fee',
};

const BILLS_PAGE_SIZE = 200;

// Wording for each ledger. `types` are the bill types it lists and can create.
const LEDGERS = {
  utility: { types: ['utility'], noun: 'utility bill', create: 'Create Utility Bill', description: 'e.g. November Water/Sewer Statement', lines: 'Water Base & Usage: $42.00\nSewer Service: $23.00' },
  citation: { types: ['citation'], noun: 'citation', create: 'Issue Citation', description: 'e.g. Expired meter, 200 block of Main St', lines: 'Parking violation: $35.00\nAdministrative fee: $5.00' },
  license: { types: ['license', 'misc'], noun: 'license or fee', create: 'Create License Bill or Fee', description: 'e.g. 2027 Rental License Renewal', lines: 'Annual license: $75.00\nProcessing fee: $10.00' },
};

const TYPE_CHOICES = {
  utility: 'Utility Bill (Water / Sewer / Trash)',
  citation: 'Municipal / Parking Citation',
  license: 'License Renewal (Pet / Business)',
  misc: 'Misc. City Fee',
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

export default function BillingManagePage({ fixedBillType = 'utility', pageTitle = '', pageSubtitle = '', initialTab = '', hideTabs = false, sectionKey = 'license-fees' }) {
  const ledger = LEDGERS[fixedBillType] || LEDGERS.utility;
  const allTypes = ledger.types.join(',');
  const hasTypeChoice = ledger.types.length > 1;
  const showToast = useToast();
  // The utility ledger's tools are late fees and nothing else.
  const lateFeesOn = useFeature('utilities', 'late_fees') || fixedBillType !== 'utility';
  const tabs = useMemo(() => BILLING_TABS.filter((t) => t !== 'tools' || lateFeesOn), [lateFeesOn]);
  const [tab, setTab] = useUrlTab(sectionKey, tabs, 'ledger', initialTab);
  usePageTitle(hideTabs ? '' : { ledger: 'Bills & Ledger', create: 'Create Bill', tools: 'Import & Late Fees', reconciliation: 'Reconciliation' }[tab]);
  const [bills, setBills] = useState([]);
  const pg = usePagination(bills, 25);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [hasMore, setHasMore] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const { askConfirm, confirmDialog } = useConfirmDialog();
  const [typeFilter, setTypeFilter] = useState(allTypes);
  const [statusFilter, setStatusFilter] = useState('');
  const [q, setQ] = useState('');
  const [form, setForm] = useState({ ...EMPTY_FORM, bill_type: ledger.types[0] });
  const [lineItemsText, setLineItemsText] = useState('');
  const [saving, setSaving] = useState(false);
  const [sendImportEmails, setSendImportEmails] = useState(false);
  const [importing, setImporting] = useState(false);
  const [importErrors, setImportErrors] = useState([]);
  const [lateFeeType, setLateFeeType] = useState(hasTypeChoice ? '' : allTypes);
  const [lateFeeFlat, setLateFeeFlat] = useState('10.00');
  const [lateFeeEmails, setLateFeeEmails] = useState(false);
  const [applyingLateFees, setApplyingLateFees] = useState(false);
  const [paymentBill, setPaymentBill] = useState(null);
  const [paymentMode, setPaymentMode] = useState('payment'); // 'payment' | 'refund'
  const [payAmount, setPayAmount] = useState('');
  const [payMethod, setPayMethod] = useState('check');
  const [payRef, setPayRef] = useState('');
  const [refundReason, setRefundReason] = useState('');
  const [cancelDebt, setCancelDebt] = useState(false);
  const [recordingPayment, setRecordingPayment] = useState(false);
  const [recFrom, setRecFrom] = useState('');
  const [recTo, setRecTo] = useState('');
  const [recType, setRecType] = useState(allTypes);
  const [recStatus, setRecStatus] = useState('');
  const [recError, setRecError] = useState('');
  const [recSummary, setRecSummary] = useState([]);
  const [recTotalRows, setRecTotalRows] = useState(0);
  const [recLoading, setRecLoading] = useState(false);
  const csvRef = useRef(null);

  const recParams = new URLSearchParams({
    ...(recType ? { bill_type: recType } : {}),
    ...(recStatus ? { payment_status: recStatus } : {}),
    ...(recFrom ? { date_from: recFrom } : {}),
    ...(recTo ? { date_to: recTo } : {}),
  }).toString();

  const recSeqRef = useRef(0);

  const loadReconciliation = useCallback(async () => {
    const seq = ++recSeqRef.current;
    setRecLoading(true);
    setRecError('');
    try {
      const qs = recParams ? `?${recParams}` : '';
      const res = await api(`/api/payments/reconciliation${qs}`);
      if (seq !== recSeqRef.current) return;
      setRecSummary(res.summary || []);
      setRecTotalRows(res.total_rows || 0);
    } catch (err) {
      if (seq === recSeqRef.current) setRecError(err.message || 'Failed to load reconciliation');
    } finally {
      if (seq === recSeqRef.current) setRecLoading(false);
    }
  }, [recParams]);

  useEffect(() => {
    if (tab === 'reconciliation') loadReconciliation();
  }, [tab, loadReconciliation]);

  const billsSeqRef = useRef(0);

  const fetchBills = useCallback(async (offset) => {
    const params = new URLSearchParams({ limit: String(BILLS_PAGE_SIZE) });
    if (offset) params.set('offset', String(offset));
    if (typeFilter) params.set('bill_type', typeFilter);
    if (statusFilter) params.set('payment_status', statusFilter);
    if (q.trim()) params.set('q', q.trim());
    const data = await api(`/api/payments/bills?${params.toString()}`);
    return Array.isArray(data) ? data : [];
  }, [typeFilter, statusFilter, q]);

  const loadBills = useCallback(async () => {
    const seq = ++billsSeqRef.current;
    setLoading(true);
    setLoadingMore(false);
    try {
      const rows = await fetchBills(0);
      if (seq !== billsSeqRef.current) return;
      setBills(rows);
      setHasMore(rows.length === BILLS_PAGE_SIZE);
      setLoadError('');
    } catch (err) {
      if (seq === billsSeqRef.current) setLoadError(err.message || 'Failed to load bills');
    } finally {
      if (seq === billsSeqRef.current) setLoading(false);
    }
  }, [fetchBills]);

  const loadOlderBills = async () => {
    const seq = billsSeqRef.current;
    setLoadingMore(true);
    try {
      const rows = await fetchBills(bills.length);
      if (seq !== billsSeqRef.current) return;
      setBills((prev) => {
        const seen = new Set(prev.map((b) => b.id));
        return [...prev, ...rows.filter((b) => !seen.has(b.id))];
      });
      setHasMore(rows.length === BILLS_PAGE_SIZE);
    } catch (err) {
      showToast(err.message || 'Failed to load older bills', 'error');
    } finally {
      if (seq === billsSeqRef.current) setLoadingMore(false);
    }
  };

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

  const [createError, setCreateError] = useState(null);
  const handleCreate = async (e) => {
    e.preventDefault();
    setCreateError(null);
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
      setForm({ ...EMPTY_FORM, bill_type: ledger.types[0] });
      setLineItemsText('');
      setTab('ledger');
      await loadBills();
    } catch (err) {
      setCreateError(err);
    } finally {
      setSaving(false);
    }
  };

  const [importError, setImportError] = useState(null);
  const handleImportCsv = async (e) => {
    e.preventDefault();
    setImportError(null);
    const file = csvRef.current?.files?.[0];
    if (!file) return;
    setImporting(true);
    setImportErrors([]);
    try {
      const fd = new FormData();
      fd.append('file', file);
      fd.append('send_emails', String(sendImportEmails));
      const res = await api('/api/payments/bills/import-csv', { method: 'POST', body: fd });
      const failed = res.errors || [];
      setImportErrors(failed);
      showToast(
        `Imported CSV: ${res.created} created, ${res.updated} updated, ${res.emailed} emailed${failed.length ? `, ${failed.length} not imported` : ''}`,
        failed.length ? 'error' : 'ok',
      );
      if (csvRef.current) csvRef.current.value = '';
      await loadBills();
    } catch (err) {
      setImportError(err);
    } finally {
      setImporting(false);
    }
  };

  const [lateFeeError, setLateFeeError] = useState(null);
  const handleApplyLateFees = async (e) => {
    e.preventDefault();
    setLateFeeError(null);
    setApplyingLateFees(true);
    try {
      const post = (dry_run) => api('/api/payments/bills/apply-late-fees', {
        method: 'POST',
        body: JSON.stringify({ bill_type: lateFeeType, flat_fee: lateFeeFlat, send_emails: lateFeeEmails, dry_run }),
      });
      const preview = await post(true);
      const typeLabel = BILL_TYPE_LABELS[lateFeeType] || lateFeeType;
      if (!preview.applied) {
        showToast(`No overdue bills of type "${typeLabel}" need a late fee`, 'ok');
        return;
      }
      const ok = await confirmAction({
        title: 'Apply late fees?',
        message: `Add late fees totaling $${centsToAmount(preview.fee_total_cents)} to ${preview.applied} overdue bill(s) of type "${typeLabel}"`
          + `${lateFeeEmails ? ` and email ${preview.emails} payer(s)` : ''}?`,
        confirmLabel: 'Apply late fees',
        danger: true,
      });
      if (!ok) return;
      const res = await post(false);
      showToast(`Applied late fees to ${res.applied} overdue bill(s) (${res.emailed} emailed)`, 'ok');
      await loadBills();
    } catch (err) {
      setLateFeeError(err);
    } finally {
      setApplyingLateFees(false);
    }
  };

  const handleRecordPayment = (bill, mode = 'payment') => {
    setPaymentMode(mode);
    setPaymentBill(bill);
    setPayAmount(centsToAmount(mode === 'refund' ? amountToCents(bill.amount_paid) || amountToCents(bill.amount_due) : remainingCents(bill)));
    setCancelDebt(false);
    setPayMethod('check');
    setPayRef('');
    setRefundReason('');
  };

  const [paymentError, setPaymentError] = useState(null);
  const submitRecordPayment = async (e) => {
    e.preventDefault();
    setPaymentError(null);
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
            ...(cancelDebt && isFullRefund ? { cancel_debt: true } : {}),
          }
        : {
            payment_amount: payAmount.trim(),
            payment_method: payMethod,
            payment_ref: payRef.trim(),
          };
      if (!(await postPayment(endpoint, payload))) return;
      showToast(
        `${isRefund ? 'Recorded refund' : 'Recorded payment'} on ${paymentBill.reference_number}`,
        'ok',
      );
      setPaymentBill(null);
      await loadBills();
    } catch (err) {
      setPaymentError(err);
    } finally {
      setRecordingPayment(false);
    }
  };

  const isFullRefund = Boolean(paymentBill)
    && amountToCents(payAmount) >= (amountToCents(paymentBill.amount_paid) || amountToCents(paymentBill.amount_due));

  const handleReopen = async (bill) => {
    const reason = await askConfirm({
      title: `Reopen ${bill.reference_number}?`,
      message: bill.payment_status === 'paid'
        ? 'The last payment recorded by staff will be voided and the bill will be owed again.'
        : 'The bill will be owed again.',
      promptLabel: 'Reason (required)',
      confirmLabel: 'Reopen bill',
    });
    if (reason === null) return;
    if (!reason.trim()) {
      showToast('Enter a reason to reopen a bill', 'error');
      return;
    }
    try {
      await api(`/api/payments/bills/${bill.id}/reopen`, { method: 'POST', body: JSON.stringify({ reason: reason.trim() }) });
      showToast(`${bill.reference_number} reopened`, 'ok');
      await loadBills();
    } catch (err) {
      showToast(err.message || 'Failed to reopen bill', 'error');
    }
  };

  const handleSetStatus = async (bill, payment_status) => {
    const owed = `$${centsToAmount(remainingCents(bill))}`;
    const ok = await confirmAction(payment_status === 'paid'
      ? {
        title: 'Mark as paid?',
        message: `Record a cash or check payment of ${owed} and mark ${bill.reference_number} paid?`,
        confirmLabel: 'Mark paid',
        danger: false,
      }
      : {
        title: 'Waive this bill?',
        message: `Waive ${bill.reference_number}? The ${owed} balance will no longer be owed.`,
        confirmLabel: 'Waive bill',
        danger: true,
      });
    if (!ok) return;
    try {
      await api(`/api/payments/bills/${bill.id}`, {
        method: 'PATCH',
        body: JSON.stringify({
          payment_status,
          ...(payment_status === 'paid' ? { payment_method: 'cash_or_check' } : {}),
        }),
      });
      showToast(`${bill.reference_number} marked ${payment_status}`, 'ok');
      await loadBills();
    } catch (err) {
      showToast(err.message || 'Failed to update status', 'error');
    }
  };

  const handleDelete = async (bill) => {
    if (!(await confirmAction({ title: `Delete ${bill.reference_number}?`, message: 'The bill and its payment history will be deleted. This cannot be undone.', confirmLabel: 'Delete bill', danger: true }))) return;
    try {
      await api(`/api/payments/bills/${bill.id}`, { method: 'DELETE' });
      showToast(`Deleted ${bill.reference_number}`, 'ok');
      await loadBills();
    } catch (err) {
      showToast(err.message || 'Failed to delete bill', 'error');
    }
  };

  return (
    <section id={`section-${sectionKey}`} style={{ minWidth: 0 }}>
      <div style={{ marginBottom: '.85rem' }}>
        <h1 style={{ margin: 0 }}>{pageTitle}</h1>
        <p className="muted" style={{ margin: '.25rem 0 0' }}>
          {pageSubtitle}
        </p>
      </div>

      {!hideTabs && (
        <div className="tabs" role="tablist" aria-label="Billing sections" onKeyDown={handleTabListKeyDown}>
          <button role="tab" aria-selected={tab === 'ledger'} {...tabAttrs('billing', 'ledger', tab)} tabIndex={tab === 'ledger' ? 0 : -1} type="button" className={`btn sm${tab === 'ledger' ? ' active' : ''}`} onClick={() => setTab('ledger')}>
            Bills &amp; Ledger ({bills.length}{hasMore ? '+' : ''})
          </button>
          {fixedBillType !== 'utility' && (
            <button role="tab" aria-selected={tab === 'create'} {...tabAttrs('billing', 'create', tab)} tabIndex={tab === 'create' ? 0 : -1} type="button" className={`btn sm${tab === 'create' ? ' active' : ''}`} onClick={() => setTab('create')}>
              {ledger.create}
            </button>
          )}
          {lateFeesOn && (
            <button role="tab" aria-selected={tab === 'tools'} {...tabAttrs('billing', 'tools', tab)} tabIndex={tab === 'tools' ? 0 : -1} type="button" className={`btn sm${tab === 'tools' ? ' active' : ''}`} onClick={() => setTab('tools')}>
              {fixedBillType === 'utility' ? 'Late Fees' : 'CSV Import & Late Fees'}
            </button>
          )}
          <button role="tab" aria-selected={tab === 'reconciliation'} {...tabAttrs('billing', 'reconciliation', tab)} tabIndex={tab === 'reconciliation' ? 0 : -1} type="button" className={`btn sm${tab === 'reconciliation' ? ' active' : ''}`} onClick={() => setTab('reconciliation')}>
            GL &amp; Reconciliation
          </button>
        </div>
      )}
      <div {...(hideTabs ? {} : tabPanelAttrs('billing', tab))}>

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
              {hasTypeChoice && (
                <select aria-label="Reconcile bill type" value={recType} onChange={e => setRecType(e.target.value)} style={{ width: 'auto' }}>
                  <option value={allTypes}>All Types</option>
                  {ledger.types.map((k) => <option key={k} value={k}>{BILL_TYPE_LABELS[k]}</option>)}
                  <option value="permit">Permit Fee</option>
                  <option value="">All city billing</option>
                </select>
              )}
              <select aria-label="Reconcile payment status" value={recStatus} onChange={e => setRecStatus(e.target.value)} style={{ width: 'auto' }}>
                <option value="">All Statuses</option>
                {Object.entries(BILL_STATUS_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
              <input type="date" aria-label="From date" value={recFrom} onChange={e => setRecFrom(e.target.value)} style={{ width: 'auto' }} />
              <input type="date" aria-label="To date" value={recTo} onChange={e => setRecTo(e.target.value)} style={{ width: 'auto' }} />
              <a
                className="btn sm primary"
                href={`/api/payments/reconciliation.csv?${recParams}`}
                download="dockethall-gl-reconciliation.csv"
              >
                Export Reconciliation CSV
              </a>
            </div>
          </div>
          {recLoading ? (
            <p className="muted" style={{ margin: 0 }}>Calculating GL totals…</p>
          ) : recError ? (
            <div className="error-msg" role="alert">
              {recError} <button type="button" className="btn sm" onClick={loadReconciliation}>Try again</button>
            </div>
          ) : !recSummary.length ? (
            <EmptyState>No billing records match the selected filters.</EmptyState>
          ) : (
            <div role="region" tabIndex={0} aria-label="GL account reconciliation summary" style={{ overflowX: 'auto' }}>
            <DataTable aria-label="GL account reconciliation summary">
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
            </DataTable>
            </div>
          )}
        </div>
      )}

      {tab === 'tools' && (
        <div className="card" style={{ display: 'grid', gap: '1rem' }}>
          {fixedBillType !== 'utility' && (
            <form onSubmit={handleImportCsv} className="row" style={{ alignItems: 'flex-end', gap: '.65rem', flexWrap: 'wrap' }}>
              <FormError error={importError} fields={{ file: 'bill-csv-file' }} />
              <div className="field" style={{ flex: 1, minWidth: 240 }}>
                <label htmlFor="bill-csv-file">{`Import ${ledger.noun === 'citation' ? 'citations' : 'bills'} from a CSV file`}<RequiredMark /></label>
                <input id="bill-csv-file" ref={csvRef} type="file" accept=".csv" required />
              </div>
              <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem', paddingBottom: '.45rem' }}>
                <input type="checkbox" checked={sendImportEmails} onChange={e => setSendImportEmails(e.target.checked)} />
                Email notices
              </label>
              <a className="btn sm" href="/api/payments/bills/import-template.csv" download="dockethall-bills-import-template.csv">
                Download Template CSV
              </a>
              <BusyButton type="submit" className="btn sm primary" busy={importing}>
                {importing ? 'Importing…' : 'Import CSV'}
              </BusyButton>
            </form>
          )}
          <ImportErrors errors={importErrors} />

          <form onSubmit={handleApplyLateFees} className="row" style={fixedBillType !== 'utility' ? { alignItems: 'flex-end', gap: '.65rem', flexWrap: 'wrap', borderTop: '1px solid var(--cd-slate-200)', paddingTop: '.85rem' } : { alignItems: 'flex-end', gap: '.65rem', flexWrap: 'wrap' }}>
            <FormError error={lateFeeError} fields={{ bill_type: 'late-fee-type', flat_fee: 'late-fee-flat' }} />
            {hasTypeChoice && (
              <div className="field" style={{ maxWidth: 220 }}>
                <label htmlFor="late-fee-type">Bill Type *</label>
                <select id="late-fee-type" required value={lateFeeType} onChange={e => setLateFeeType(e.target.value)}>
                  <option value="">Choose a type…</option>
                  {ledger.types.map((k) => <option key={k} value={k}>{BILL_TYPE_LABELS[k]}</option>)}
                </select>
              </div>
            )}
            <div className="field" style={{ maxWidth: 200 }}>
              <label htmlFor="late-fee-flat">Overdue Late Fee ($)<RequiredMark /></label>
              <input id="late-fee-flat" required value={lateFeeFlat} onChange={e => setLateFeeFlat(e.target.value)} />
            </div>
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem', paddingBottom: '.45rem' }}>
              <input type="checkbox" checked={lateFeeEmails} onChange={e => setLateFeeEmails(e.target.checked)} />
              Email past-due notices
            </label>
            <BusyButton type="submit" className="btn sm" busy={applyingLateFees}>
              {applyingLateFees ? 'Working…' : 'Apply Late Fees to Overdue Bills'}
            </BusyButton>
          </form>
        </div>
      )}

      {tab === 'create' && (
        <div className="card">
          <h2 style={{ marginTop: 0 }}>{ledger.create}</h2>
          <form onSubmit={handleCreate}>
            <FormError error={createError} fields={{ bill_type: 'bill-type', reference_number: 'bill-ref', account_number: 'bill-acct', gl_account_code: 'bill-gl', amount_due: 'bill-amt', due_date: 'bill-due', description: 'bill-desc', payer_name: 'bill-name', payer_email: 'bill-email', service_address: 'bill-addr', line_items: 'bill-lines' }} />
            <div className="row" style={{ marginBottom: '.75rem' }}>
              {hasTypeChoice && (
              <div className="field" style={{ flex: 1, minWidth: 160 }}>
                <label htmlFor="bill-type">Type *</label>
                <select aria-required="true" id="bill-type" value={form.bill_type} onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, bill_type: value })); }}>
                  {ledger.types.map((k) => <option key={k} value={k}>{TYPE_CHOICES[k]}</option>)}
                </select>
              </div>
              )}
              <div className="field" style={{ flex: 1, minWidth: 160 }}>
                <label htmlFor="bill-ref">{fixedBillType === 'citation' ? 'Citation # (optional)' : 'Reference # (optional)'}</label>
                <input id="bill-ref" placeholder="Auto-generated if blank" value={form.reference_number} onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, reference_number: value })); }} />
              </div>
              <div className="field" style={{ flex: 1, minWidth: 160 }}>
                <label htmlFor="bill-acct">Account # (optional)</label>
                <input id="bill-acct" placeholder="e.g. ACCT-1042" value={form.account_number} onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, account_number: value })); }} />
              </div>
              <div className="field" style={{ flex: 1, minWidth: 150 }}>
                <label htmlFor="bill-gl">GL Account Code</label>
                <input id="bill-gl" placeholder="e.g. 601-43200" value={form.gl_account_code} onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, gl_account_code: value })); }} />
              </div>
            </div>
            <div className="row" style={{ marginBottom: '.75rem' }}>
              <div className="field" style={{ flex: 1, minWidth: 160 }}>
                <label htmlFor="bill-amt">Total Amount Due *</label>
                <input id="bill-amt" required placeholder="e.g. $65.00" value={form.amount_due} onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, amount_due: value })); }} />
              </div>
              <div className="field" style={{ flex: 1, minWidth: 150 }}>
                <label htmlFor="bill-due">Due Date</label>
                <input id="bill-due" type="date" value={form.due_date} onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, due_date: value })); }} />
              </div>
              <div className="field" style={{ flex: 2, minWidth: 200 }}>
                <label htmlFor="bill-desc">Description</label>
                <input id="bill-desc" placeholder={ledger.description} value={form.description} onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, description: value })); }} />
              </div>
            </div>
            <div className="row" style={{ marginBottom: '.75rem' }}>
              <div className="field" style={{ flex: 1, minWidth: 160 }}>
                <label htmlFor="bill-name">Payer Name</label>
                <input id="bill-name" value={form.payer_name} onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, payer_name: value })); }} />
              </div>
              <div className="field" style={{ flex: 1, minWidth: 180 }}>
                <label htmlFor="bill-email">Payer Email (links to My Account)</label>
                <input id="bill-email" type="email" autoComplete="email" value={form.payer_email} onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, payer_email: value })); }} />
              </div>
              <div className="field" style={{ flex: 1, minWidth: 180 }}>
                <label htmlFor="bill-addr">Service / Property Address</label>
                <input id="bill-addr" value={form.service_address} onChange={(e) => { const { value } = e.target; setForm(f => ({ ...f, service_address: value })); }} />
              </div>
            </div>
            <div className="field" style={{ marginBottom: '.75rem' }}>
              <label htmlFor="bill-lines">Line Items (optional, one per line as <code>Label: $Amount</code>)</label>
              <textarea
                id="bill-lines"
                rows={2}
                placeholder={ledger.lines}
                value={lineItemsText}
                onChange={e => setLineItemsText(e.target.value)}
              />
            </div>
            <BusyButton type="submit" className="btn primary" busy={saving}>
              {saving ? 'Saving…' : ledger.create}
            </BusyButton>
          </form>
        </div>
      )}

      {tab === 'ledger' && <UnappliedPaymentsCard onResolved={loadBills} />}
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
          {hasTypeChoice && (
            <select aria-label="Filter by bill type" value={typeFilter} onChange={e => setTypeFilter(e.target.value)} style={{ width: 'auto' }}>
              <option value={allTypes}>All Types</option>
              {ledger.types.map((k) => <option key={k} value={k}>{BILL_TYPE_LABELS[k]}</option>)}
            </select>
          )}
          <select aria-label="Filter by payment status" value={statusFilter} onChange={e => setStatusFilter(e.target.value)} style={{ width: 'auto' }}>
            <option value="">All Statuses</option>
            {Object.entries(BILL_STATUS_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </div>

        {loading ? (
          <LoadingSkeleton variant="table" label="Loading bills…" />
        ) : loadError ? (
          <div className="error-msg" role="alert">
            {loadError} <button type="button" className="btn sm" onClick={loadBills}>Try again</button>
          </div>
        ) : bills.length === 0 ? (
          <p className="muted">{q.trim() || statusFilter ? 'Nothing matches these filters.' : `No ${ledger.noun === 'license or fee' ? 'license bills or fees' : `${ledger.noun}s`} yet.`}</p>
        ) : (
          <>
          <div role="region" aria-label="Bills and ledger" tabIndex={0} style={{ overflowX: 'auto' }}>
            <DataTable aria-label="Bills and ledger">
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
                    <td>{formatDateOnly(b.due_date, '—')}</td>
                    <td>
                      <StatusBadge status={b.payment_status} label={BILL_STATUS_LABELS[b.payment_status]} />
                    </td>
                    <td>
                      <div className="actions">
                        {!OPEN_BILL_STATUSES.includes(b.payment_status) && (
                          <a className="btn sm" aria-label={`PDF receipt for bill ${b.reference_number} (opens in new tab)`} href={`/api/payments/bills/${b.id}/receipt.pdf`} target="_blank" rel="noreferrer">
                            PDF
                            <span className="sr-only"> (opens in new tab)</span>
                          </a>
                        )}
                        {OPEN_BILL_STATUSES.includes(b.payment_status) && (
                          <button type="button" className="btn sm" aria-label={`Record Payment for bill ${b.reference_number}`} onClick={() => handleRecordPayment(b, 'payment')}>
                            Record Payment
                          </button>
                        )}
                        <ActionMenu
                          label={`More actions for bill ${b.reference_number}`}
                          items={[
                            { label: 'PDF', ariaLabel: `PDF receipt for bill ${b.reference_number} (opens in new tab)`, href: `/api/payments/bills/${b.id}/receipt.pdf`, target: '_blank', rel: 'noreferrer', hidden: !OPEN_BILL_STATUSES.includes(b.payment_status) },
                            { label: 'Mark Paid', hidden: !OPEN_BILL_STATUSES.includes(b.payment_status), onClick: () => handleSetStatus(b, 'paid') },
                            { label: 'Refund', hidden: !['paid', 'partial'].includes(b.payment_status), onClick: () => handleRecordPayment(b, 'refund') },
                            { label: 'Waive', hidden: b.payment_status !== 'unpaid', onClick: () => handleSetStatus(b, 'waived') },
                            { label: 'Reopen', hidden: !['paid', 'waived', 'refunded'].includes(b.payment_status), onClick: () => handleReopen(b) },
                            { label: 'Delete', danger: true, hidden: b.payment_status !== 'unpaid' || Boolean(b.amount_paid), onClick: () => handleDelete(b) },
                          ]}
                        />
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </DataTable>
          </div>
          <Pagination
            page={pg.page}
            totalPages={pg.totalPages}
            totalItems={pg.totalItems}
            pageSize={pg.pageSize}
            onPageChange={pg.setPage}
            onPageSizeChange={pg.setPageSize}
          />
          {hasMore && (
            <p style={{ margin: '.5rem 0 0' }}>
              Showing the newest {bills.length} bills.{' '}
              <BusyButton type="button" className="btn sm" busy={loadingMore} onClick={loadOlderBills}>
                {loadingMore ? 'Loading…' : 'Load older bills'}
              </BusyButton>
            </p>
          )}
          </>
        )}
      </div>
      )}

      {paymentBill && (
        <ModalDialog
          ariaLabelledBy="record-payment-title"
          onClose={() => { if (!recordingPayment) setPaymentBill(null); }}
          className="modal-backdrop"
        >
          <div className="modal-card sm">
            <ModalHeader id="record-payment-title" onClose={() => { if (!recordingPayment) setPaymentBill(null); }}>{paymentMode === 'refund' ? 'Record Refund' : 'Record Payment'} — {paymentBill.reference_number}</ModalHeader>
            <p className="muted" style={{ marginTop: 0, fontSize: '.88rem' }}>
              Amount Due: <strong>{paymentBill.amount_due}</strong>
              {paymentBill.amount_paid ? ` · Paid: ${paymentBill.amount_paid}` : ''}
            </p>
            <form onSubmit={submitRecordPayment} style={{ display: 'grid', gap: '.75rem' }}>
              <FormError error={paymentError} fields={{ payment_amount: 'pay-modal-amount', refund_amount: 'pay-modal-amount', payment_method: 'pay-modal-method', payment_ref: 'pay-modal-ref', reason: 'pay-modal-reason' }} />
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
                  <input id="pay-modal-reason" value={refundReason} onChange={(e) => setRefundReason(e.target.value)} placeholder="e.g. Overpayment / Returned check" />
                  <label style={{ display: 'flex', alignItems: 'center', gap: '.35rem', marginTop: '.5rem' }}>
                    <input type="checkbox" checked={cancelDebt && isFullRefund} disabled={!isFullRefund} onChange={(e) => setCancelDebt(e.target.checked)} />
                    Also cancel this bill (nothing more is owed)
                  </label>
                  <p className="muted" style={{ margin: '.25rem 0 0', fontSize: '.82rem' }}>
                    Otherwise the refunded amount is owed again.
                  </p>
                </div>
              )}
              <div className="actions" style={{ justifyContent: 'flex-end', marginTop: '.25rem' }}>
                <BusyButton type="button" className="btn" busy={recordingPayment} onClick={() => setPaymentBill(null)}>Cancel</BusyButton>
                <BusyButton type="submit" className="btn primary" busy={recordingPayment}>
                  {recordingPayment ? 'Saving…' : (paymentMode === 'refund' ? 'Record Refund' : 'Record Payment')}
                </BusyButton>
              </div>
            </form>
          </div>
        </ModalDialog>
      )}
      {confirmDialog}
      </div>
    </section>
  );
}
