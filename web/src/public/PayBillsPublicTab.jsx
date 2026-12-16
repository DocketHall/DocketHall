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


import React, { useEffect, useState } from 'react';
import ModalDialog from '../core/ModalDialog.jsx';
import { formatDate } from '../core/api.js';
import { safeHttpUrl } from '../core/safeUrl.js';
import ServiceIcon from '../core/ServiceIcon.jsx';
import { buildItemPaymentUrl } from '../modules/permits/paymentUrl.js';

export default function PayBillsPublicTab({ billType = '' }) {
  const [query, setQuery] = useState('');
  const [results, setResults] = useState(null);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState('');
  const [paymentsEnabled, setPaymentsEnabled] = useState(false);
  const [externalPaymentUrl, setExternalPaymentUrl] = useState('');
  const [payingId, setPayingId] = useState(null);
  const [payMsg, setPayMsg] = useState('');
  const [contestBill, setContestBill] = useState(null);
  const [contestReason, setContestReason] = useState('');
  const [contesting, setContesting] = useState(false);
  const [contestErr, setContestErr] = useState('');

  useEffect(() => {
    fetch('/api/payments/config')
      .then((r) => (r.ok ? r.json() : {}))
      .then((d) => {
        setPaymentsEnabled(Boolean(d?.enabled));
        setExternalPaymentUrl(String(d?.external_payment_url || '').trim());
      })
      .catch(() => {});
    const params = new URLSearchParams(window.location.search);
    const sid = params.get('session_id');
    if (params.get('payment') === 'success' && sid) {
      fetch('/api/payments/verify-session', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ session_id: sid }),
      })
        .then((r) => (r.ok ? r.json() : {}))
        .then((res) => {
          if (res?.paid) setPayMsg('Payment received! Your account balance has been updated.');
          window.history.replaceState({}, '', window.location.pathname + window.location.hash);
        })
        .catch(() => {});
    }
  }, []);

  const lookup = async (e) => {
    e.preventDefault();
    const term = query.trim();
    if (term.length < 3) {
      setErr('Please enter at least 3 characters (Account # or Citation/Reference #).');
      return;
    }
    setErr('');
    setLoading(true);
    try {
      const r = await fetch(`/api/payments/bills/public-lookup?q=${encodeURIComponent(term)}`);
      if (!r.ok) {
        const d = await r.json().catch(() => ({}));
        throw new Error(d.detail || 'Lookup failed');
      }
      const list = await r.json();
      setResults(billType ? (Array.isArray(list) ? list.filter((b) => b.bill_type === billType) : []) : list);
    } catch (ex) {
      setErr(ex.message || 'Lookup failed');
      setResults(null);
    } finally {
      setLoading(false);
    }
  };

  const startPay = async (bill) => {
    setPayingId(bill.id);
    setErr('');
    try {
      const r = await fetch('/api/payments/checkout', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          item_type: 'bill',
          item_id: bill.id,
          reference_number: bill.reference_number || '',
        }),
      });
      const d = await r.json().catch(() => ({}));
      const safeUrl = safeHttpUrl(d?.checkout_url);
      if (!r.ok || !safeUrl) {
        throw new Error(d.detail || 'Unable to start online checkout');
      }
      window.location.href = safeUrl;
    } catch (ex) {
      setErr(ex.message || 'Checkout failed');
      setPayingId(null);
    }
  };

  return (
    <div className="card">
      <div style={{ display: 'flex', alignItems: 'center', gap: '.75rem', marginBottom: '.5rem' }}>
        <ServiceIcon id={billType === 'utility' ? 'utilities' : (billType === 'citation' ? 'citations' : 'pay')} size={20} badge />
        <h2 style={{ margin: 0 }}>
          {billType === 'utility'
            ? 'Pay Utility Bill'
            : (billType === 'citation' ? 'Pay or Contest Municipal Citation' : 'Pay Utility Bill, Citation or Municipal Fee')}
        </h2>
      </div>
      <p className="muted" style={{ marginTop: 0 }}>
        Look up water/sewer utility statements, municipal or parking citations, license renewals, or other city fees by your exact Account # or Reference / Citation #.
      </p>
      {payMsg && <div className="ok-msg" role="status" style={{ marginBottom: '.75rem' }}>{payMsg}</div>}
      <form onSubmit={lookup} className="row" style={{ gap: '.5rem', marginBottom: '1rem' }}>
        <input
          id="pay-lookup-q"
          aria-label="Utility account number or citation reference number"
          aria-invalid={Boolean(err)}
          aria-describedby={err ? 'pay-lookup-err' : undefined}
          placeholder="Enter Account # (e.g. ACCT-1042) or Reference # (e.g. UTIL-00001, CIT-00002)…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          style={{ flex: 1, minWidth: 260 }}
        />
        <button type="submit" className="btn primary" disabled={loading}>
          {loading ? 'Searching…' : 'Look Up Balance'}
        </button>
      </form>
      {err && <div id="pay-lookup-err" className="error-msg" role="alert">{err}</div>}
      {Array.isArray(results) && (
        results.length === 0 ? (
          <p className="muted" role="status">No matching utility bills, citations, or fees found for "{query.trim()}".</p>
        ) : (
          <div style={{ overflowX: 'auto' }} tabIndex={0} role="region" aria-label="Scrollable bills, citations, and fees">
            <table>
              <caption className="sr-only">Public bills, citations, and fees</caption>
              <thead>
                <tr>
                  <th scope="col">Reference #</th>
                  <th scope="col">Type</th>
                  <th scope="col">Account / Address</th>
                  <th scope="col">Description</th>
                  <th scope="col">Due Date</th>
                  <th scope="col">Amount</th>
                  <th scope="col">Status</th>
                  <th scope="col">Action</th>
                </tr>
              </thead>
              <tbody>
                {results.map((b) => (
                  <tr key={b.id}>
                    <td>
                      <strong>{b.reference_number}</strong>
                      {b.late_fee_applied && <div><span className="badge draft">Late Fee Added</span></div>}
                      {b.dispute_status === 'contested' && <div><span className="badge draft">Hearing Requested</span></div>}
                    </td>
                    <td>{b.bill_type}</td>
                    <td>{b.account_number || b.service_address || '—'}</td>
                    <td>
                      <div>{b.description || '—'}</div>
                      {Array.isArray(b.line_items) && b.line_items.length > 0 && (
                        <div className="muted" style={{ fontSize: '.78rem' }}>
                          {b.line_items.map((li) => `${li.label}${li.amount ? `: ${li.amount}` : ''}`).join(' · ')}
                        </div>
                      )}
                    </td>
                    <td>{b.due_date ? formatDate(b.due_date) : '—'}</td>
                    <td>
                      <strong>{b.amount_due}</strong>
                      {b.amount_paid && <div className="muted" style={{ fontSize: '.78rem' }}>Paid: {b.amount_paid}</div>}
                    </td>
                    <td>
                      <span className={`badge ${b.payment_status === 'paid' ? 'active' : (b.payment_status === 'waived' ? 'draft' : 'disabled')}`}>
                        {b.payment_status}
                      </span>
                    </td>
                    <td>
                      <div className="actions">
                        <a
                          className="btn sm"
                          href={`/api/payments/public/bills/${encodeURIComponent(b.reference_number)}/receipt.pdf`}
                          target="_blank"
                          rel="noreferrer"
                        >
                          PDF
                          <span className="sr-only"> receipt for {b.reference_number} (opens in new tab)</span>
                        </a>
                        {b.payment_status === 'unpaid' && (
                          <>
                            {paymentsEnabled ? (
                              <button
                                type="button"
                                className="btn sm primary"
                                aria-label={payingId === b.id ? `Redirecting to pay ${b.reference_number}` : `Pay Online for ${b.reference_number}`}
                                disabled={payingId === b.id}
                                onClick={() => startPay(b)}
                              >
                                {payingId === b.id ? 'Redirecting…' : 'Pay Online'}
                              </button>
                            ) : externalPaymentUrl ? (
                              <a
                                className="btn sm primary"
                                href={buildItemPaymentUrl(externalPaymentUrl, b)}
                                target="_blank"
                                rel="noreferrer"
                              >
                                Pay Online
                                <span className="sr-only"> for {b.reference_number} (opens in new tab)</span>
                              </a>
                            ) : (
                              <span className="muted" style={{ fontSize: '.82rem' }}>Pay at City Hall</span>
                            )}
                            {b.bill_type === 'citation' && b.dispute_status !== 'contested' && (
                              <button
                                type="button"
                                className="btn sm"
                                aria-label={`Contest citation ${b.reference_number}`}
                                onClick={() => {
                                  setContestBill(b);
                                  setContestReason('');
                                  setContestErr('');
                                }}
                              >
                                Contest
                              </button>
                            )}
                          </>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )
      )}

      {contestBill && (
        <ModalDialog
          ariaLabelledBy="contest-bill-title"
          onClose={() => { if (!contesting) setContestBill(null); }}
          style={{
            position: 'fixed', inset: 0, background: 'rgba(15, 23, 42, 0.45)',
            display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '1rem', zIndex: 1000,
          }}
        >
          <div className="card" style={{ width: '100%', maxWidth: '460px', margin: 0 }}>
            <h3 id="contest-bill-title" style={{ marginTop: 0 }}>Contest Citation — {contestBill.reference_number}</h3>
            <p className="muted" style={{ marginTop: 0, fontSize: '.88rem' }}>
              Explain why you are contesting this citation or requesting a formal hearing.
            </p>
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                if (!contestReason.trim()) return;
                setContesting(true);
                setContestErr('');
                try {
                  const r = await fetch('/api/payments/public/bills/contest', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ reference_number: contestBill.reference_number, reason: contestReason.trim() }),
                  });
                  const updated = await r.json().catch(() => ({}));
                  if (!r.ok) throw new Error(updated.detail || 'Failed to submit contest request.');
                  setResults((prev) => (prev || []).map((x) => (x.id === contestBill.id ? updated : x)));
                  setPayMsg(`Hearing/contest request submitted for ${contestBill.reference_number}.`);
                  setContestBill(null);
                } catch (e2) {
                  setContestErr(e2.message || 'Failed to submit contest request.');
                } finally {
                  setContesting(false);
                }
              }}
              style={{ display: 'grid', gap: '.75rem' }}
            >
              {contestErr && <div className="error-msg" role="alert">{contestErr}</div>}
              <div className="field">
                <label htmlFor="contest-reason-input">Reason for Contest / Hearing Request *</label>
                <textarea
                  id="contest-reason-input"
                  rows={4}
                  required
                  value={contestReason}
                  onChange={(e) => setContestReason(e.target.value)}
                  placeholder="Describe the reason for your dispute..."
                />
              </div>
              <div className="actions" style={{ justifyContent: 'flex-end' }}>
                <button type="button" className="btn" disabled={contesting} onClick={() => setContestBill(null)}>Cancel</button>
                <button type="submit" className="btn primary" disabled={contesting}>{contesting ? 'Submitting…' : 'Submit Request'}</button>
              </div>
            </form>
          </div>
        </ModalDialog>
      )}
    </div>
  );
}


