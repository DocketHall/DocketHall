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


import React, { useEffect, useRef, useState } from 'react';
import { announce } from '../core/announce.js';
import BusyButton from '../core/BusyButton.jsx';
import RequestAccessibleVersionButton from '../core/RequestAccessibleVersionButton.jsx';
import Field from '../core/Field.jsx';
import FormError from '../core/FormError.jsx';
import { countFound } from './useResultAnnouncement.js';
import DataTable from '../core/DataTable.jsx';
import { ApiError, formatApiError, formatDateOnly } from '../core/api.js';
import { BILL_STATUS_LABELS, OPEN_BILL_STATUSES, amountToCents, centsToAmount, confirmPayment, remainingCents } from '../core/billPayments.js';
import { safeHttpUrl } from '../core/safeUrl.js';
import { buildItemPaymentUrl } from '../core/paymentUrl.js';
import { validationError } from '../core/http.js';
import { publicData, publicRequest } from '../core/publicRequest.js';
import { replaceUrl } from '../core/router.js';
import { useViewFocus } from '../core/useViewFocus.js';
import ContestCitation from './payBills/ContestCitation.jsx';
import { keepProofForReturn, takeProofForReturn } from './payBills/payReturn.js';

const PROOF_HINT = 'With an Account #: a Reference # or the amount of a recent bill. With a Reference #: your Account #, street number, last name (for a business, its full name), or the utility bill amount. Not needed for your own bills when you are signed in with a verified email.';

export default function PayBillsPublicTab({ billType = '', me = null, publicFeatures = /** @type {Record<string, Record<string, boolean>>} */ ({}) }) {
  const canContest = publicFeatures.citations?.online_contest !== false;
  const [query, setQuery] = useState(() => new URLSearchParams(window.location.search).get('ref') || '');
  const [proof, setProof] = useState('');
  const [searched, setSearched] = useState({ term: '', proof: '' });
  const [results, setResults] = useState(null);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState(null);
  // The bill named in the address, when it takes a second detail to open it.
  const [lockedRef, setLockedRef] = useState('');
  const [paymentsEnabled, setPaymentsEnabled] = useState(false);
  const [externalPaymentUrl, setExternalPaymentUrl] = useState('');
  const [payingId, setPayingId] = useState(null);
  const [payMsg, setPayMsg] = useState('');
  const [payErr, setPayErr] = useState('');
  const [contestBill, setContestBill] = useState(null);
  const payMsgRef = useRef(null);
  const lookups = useRef(0);
  const opened = useRef(false);
  useViewFocus(contestBill?.id);

  /** The bills these details open, or null when a newer lookup has started. */
  const fetchBills = async (term, detail) => {
    const seq = ++lookups.current;
    const params = new URLSearchParams({ q: term });
    if (detail) params.set('verify', detail);
    const r = await publicRequest(`/api/payments/bills/public-lookup?${params}`);
    const data = await r.json().catch(() => (r.ok ? [] : {}));
    if (seq !== lookups.current) return null;
    if (!r.ok) throw new ApiError(formatApiError(data, 'Lookup failed'), r.status, data?.detail);
    const list = Array.isArray(data) ? data : [];
    return billType ? list.filter((b) => b.bill_type === billType) : list;
  };

  const showBills = (found, term, detail) => {
    setSearched({ term, proof: detail });
    setResults(found);
    announce(found.length ? countFound(found.length, 'bill') : `No matching bills, citations, or fees found for "${term}".`);
  };

  /**
   * Open the bill named in the address without asking again. The server shows it only to its signed-in owner, or
   * with the detail this tab kept when it left for the payment page; anyone else is asked for the detail.
   */
  const openNamedBill = async (ref) => {
    const detail = takeProofForReturn(ref);
    if (ref.length < 3 || lookups.current) return;
    const found = await fetchBills(ref, detail).catch(() => []);
    if (!found) return;
    if (!found.length) {
      setLockedRef(ref);
      return;
    }
    if (detail) setProof(detail);
    showBills(found, ref, detail);
  };

  useEffect(() => {
    if (opened.current) return;
    opened.current = true;
    publicData('/api/payments/config', {})
      .then((d) => {
        setPaymentsEnabled(Boolean(d?.enabled));
        setExternalPaymentUrl(String(d?.external_payment_url || '').trim());
      })
      .catch(() => {});
    const params = new URLSearchParams(window.location.search);
    const sid = params.get('session_id');
    const ref = (params.get('ref') || '').trim();
    let paymentChecked = Promise.resolve();
    if (params.get('payment') === 'success' && sid) {
      paymentChecked = publicRequest('/api/payments/verify-session', { method: 'POST', json: { session_id: sid } })
        .then((r) => {
          if (!r.ok) throw new Error('Not confirmed');
          return r.json();
        })
        .then((res) => {
          setPayMsg(res?.paid
            ? 'Payment received. Thank you!'
            : 'Your payment is still processing. Your balance will update once it clears.');
          const rest = new URLSearchParams(window.location.search);
          rest.delete('payment');
          rest.delete('session_id');
          const qs = rest.toString();
          replaceUrl(`${window.location.pathname}${qs ? `?${qs}` : ''}${window.location.hash}`, window.history.state);
        })
        .catch(() => setPayErr('We could not confirm your payment yet. If you were charged, please do not pay again; contact the city.'));
    }
    // Afterwards, so that the bill shows what was just paid.
    if (ref) paymentChecked.then(() => openNamedBill(ref));
  // Only for the address the page was opened with.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const lookup = async (e) => {
    e.preventDefault();
    if (loading) return;
    const term = query.trim();
    if (term.length < 3) {
      const text = 'Please enter at least 3 characters (Account # or Citation/Reference #).';
      setErr(validationError([{ loc: ['query', 'q'], msg: text }]));
      return;
    }
    setErr(null);
    setLockedRef('');
    setLoading(true);
    try {
      const found = await fetchBills(term, proof.trim());
      if (found) showBills(found, term, proof.trim());
    } catch (ex) {
      setErr(ex);
      setResults(null);
    } finally {
      setLoading(false);
    }
  };

  // A bill found by its reference is proved again by the detail entered, and one found by account by that account.
  const proofFor = (b) => (
    searched.term.toUpperCase() === String(b.reference_number || '').toUpperCase() ? searched.proof : (b.account_number || '')
  );
  const proofQuery = (b) => (proofFor(b) ? `?verify=${encodeURIComponent(proofFor(b))}` : '');

  const startPay = async (bill) => {
    const amount = `$${centsToAmount(remainingCents(bill))}`;
    if (!(await confirmPayment(`${bill.bill_type === 'citation' ? 'citation' : 'bill'} ${bill.reference_number}`, amount))) return;
    setPayingId(bill.id);
    setErr(null);
    try {
      const r = await publicRequest('/api/payments/checkout', {
        method: 'POST',
        json: { item_type: 'bill', item_id: bill.id, reference_number: bill.reference_number || '', verify: proofFor(bill) },
      });
      const d = await r.json().catch(() => ({}));
      const safeUrl = safeHttpUrl(d?.checkout_url);
      if (!r.ok || !safeUrl) {
        throw new ApiError(formatApiError(d, 'Unable to start online checkout'), r.status, d?.detail);
      }
      keepProofForReturn(bill.reference_number, proofFor(bill));
      window.location.assign(safeUrl);
    } catch (ex) {
      setErr(ex);
      setPayingId(null);
    }
  };

  if (contestBill) {
    return (
      <div className="card">
        <ContestCitation
          bill={contestBill}
          verify={proofFor(contestBill)}
          me={me}
          onClose={() => setContestBill(null)}
          onContested={(updated) => {
            setResults((prev) => (prev || []).map((x) => (x.id === contestBill.id ? updated : x)));
            setPayMsg(`Hearing/contest request sent for ${contestBill.reference_number}. The city will reply to the contact details you gave.`);
            setContestBill(null);
            // The Contest button that opened the form no longer exists.
            setTimeout(() => payMsgRef.current?.focus(), 0);
          }}
        />
      </div>
    );
  }

  return (
    <div className="card">
      <p className="muted" style={{ marginTop: 0 }}>
        Look up water/sewer utility statements, municipal or parking citations, license renewals, or other city fees by Reference / Citation # or Account #, together with one more detail from your bill.
      </p>
      {payMsg && <div ref={payMsgRef} tabIndex={-1} className="ok-msg" role="status" style={{ marginBottom: '.75rem' }}>{payMsg}</div>}
      {payErr && <div className="error-msg" role="alert" style={{ marginBottom: '.75rem' }}>{payErr}</div>}
      <form onSubmit={lookup} className="form-stack" style={{ marginBottom: '1rem' }}>
        <div className="field-row">
          <Field label="Account # or Reference / Citation #" hint="Printed on your bill or citation." required>
            <input name="q" maxLength={64} value={query} onChange={(e) => setQuery(e.target.value)} />
          </Field>
          <Field label="Second detail from your bill" hint={PROOF_HINT}>
            <input name="verify" maxLength={64} value={proof} onChange={(e) => setProof(e.target.value)} />
          </Field>
        </div>
        <FormError error={err} />
        <div className="form-actions">
          <BusyButton type="submit" className="btn primary" busy={loading}>
            {loading ? 'Searching…' : 'Look Up Balance'}
          </BusyButton>
        </div>
      </form>
      <div role="status">
        {lockedRef && <p>To see bill {lockedRef}, enter a second detail from it.</p>}
      </div>
      {Array.isArray(results) && (
        results.length === 0 ? (
          <p className="muted">
            No matching utility bills, citations, or fees found for "{searched.term}".{' '}
            {searched.proof
              ? 'Check that both details match your bill. With an Account #, the second detail must be a Reference # or a recent bill amount.'
              : 'Also enter a second detail from your bill.'}
          </p>
        ) : (
          <div role="region" aria-label="Public bills, citations, and fees" tabIndex={0} style={{ overflowX: 'auto' }}>
            <DataTable>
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
                    <td>{formatDateOnly(b.due_date, '—')}</td>
                    <td>
                      <strong>{b.amount_due}</strong>
                      {b.amount_paid && <div className="muted" style={{ fontSize: '.78rem' }}>Paid: {b.amount_paid}</div>}
                      {b.payment_status === 'partial' && <div><strong>Still due: ${centsToAmount(remainingCents(b))}</strong></div>}
                    </td>
                    <td>
                      <span className={`badge ${b.payment_status === 'paid' ? 'active' : (b.payment_status === 'waived' ? 'draft' : 'disabled')}`}>
                        {BILL_STATUS_LABELS[b.payment_status] || b.payment_status}
                      </span>
                    </td>
                    <td>
                      <div className="actions">
                        <a className="btn sm" aria-label={`PDF receipt for bill ${b.reference_number} (opens in new tab)`} href={`/api/payments/public/bills/${encodeURIComponent(b.reference_number)}/receipt.pdf${proofQuery(b)}`} target="_blank" rel="noreferrer">
                          PDF
                        <span className="sr-only"> (opens in new tab)</span></a>
                        <RequestAccessibleVersionButton me={me} documentTitle={`Receipt for bill ${b.reference_number}`} documentUrl={`/api/payments/bills/${b.id}/receipt.pdf`} />
                        {OPEN_BILL_STATUSES.includes(b.payment_status) && (
                          <>
                            {paymentsEnabled ? (
                              <BusyButton
                                className="btn sm primary"
                                aria-label={payingId === b.id ? `Redirecting to pay bill ${b.reference_number}` : `Pay Online for bill ${b.reference_number}`}
                                busy={payingId === b.id}
                                onClick={() => startPay(b)}
                              >
                                {payingId === b.id ? 'Redirecting…' : 'Pay Online'}
                              </BusyButton>
                            ) : externalPaymentUrl ? (
                              <a
                                className="btn sm primary"
                                aria-label={`Pay Online for bill ${b.reference_number} (opens in new tab)`}
                                href={buildItemPaymentUrl(externalPaymentUrl, amountToCents(b.amount_paid) ? { ...b, amount_due: centsToAmount(remainingCents(b)) } : b)}
                                target="_blank"
                                rel="noreferrer"
                              >
                                Pay Online
                              <span className="sr-only"> (opens in new tab)</span></a>
                            ) : (
                              <span className="muted" style={{ fontSize: '.82rem' }}>Pay at City Hall</span>
                            )}
                            {canContest && b.bill_type === 'citation' && b.payment_status === 'unpaid' && !b.dispute_status && (
                              <button
                                type="button"
                                className="btn sm"
                                aria-label={`Contest citation ${b.reference_number}`}
                                onClick={() => setContestBill(b)}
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
            </DataTable>
          </div>
        )
      )}
    </div>
  );
}


