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


import React, { useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { announce } from '../core/announce.js';
import BusyButton from '../core/BusyButton.jsx';
import Field from '../core/Field.jsx';
import FormError from '../core/FormError.jsx';
import { countFound } from './useResultAnnouncement.js';
import { ApiError, formatApiError } from '../core/api.js';
import { confirmPayment, remainingCents } from '../core/billPayments.js';
import { formatCents } from '../core/money.js';
import { safeHttpUrl } from '../core/safeUrl.js';
import { validationError } from '../core/http.js';
import { publicRequest } from '../core/publicRequest.js';
import { useViewFocus } from '../core/useViewFocus.js';
import type { UserPayload } from '../core/types.js';
import BillResults from './payBills/BillResults.jsx';
import ContestCitation from './payBills/ContestCitation.jsx';
import { keepProofForReturn, takeProofForReturn } from './payBills/payReturn.js';
import { useOpenedAddress } from './payBills/useOpenedAddress.js';
import type { PublicBill } from './payBills/types.js';
import type { PublicFeatures } from './types.js';
import { receiptNote } from '../core/receiptNote.js';

const BILL_WORDS = {
  intro: 'Look up water/sewer utility statements, municipal or parking citations, license renewals, or other city fees by Reference / Citation # or Account #, together with one more detail from your bill.',
  proof: 'Second detail from your bill',
  hint: 'With an Account #: a Reference #, or your street number or last name (for a business, its full name). With a Reference #: your Account #, street number, last name (for a business, its full name), or the utility bill amount. Not needed for your own bills when you are signed in with a verified email.',
};
const CITATION_WORDS = {
  intro: 'Look up a parking or municipal code citation by Citation # or Account #, together with one more detail from it.',
  proof: 'Second detail from your citation',
  hint: 'With a Citation #: your street number or last name (for a business, its full name). If the citation has neither, its amount. With an Account #: the Citation #. Not needed for your own citations when you are signed in with a verified email.',
};

export default function PayBillsPublicTab({ billType = '', me = null, publicFeatures = {} }: {
  billType?: string;
  me?: UserPayload | null;
  publicFeatures?: PublicFeatures;
}) {
  const words = billType === 'citation' ? CITATION_WORDS : BILL_WORDS;
  const canContest = publicFeatures.citations?.online_contest !== false;
  const [query, setQuery] = useState(() => new URLSearchParams(window.location.search).get('ref') || '');
  const [proof, setProof] = useState('');
  const [searched, setSearched] = useState({ term: '', proof: '' });
  const [results, setResults] = useState<PublicBill[] | null>(null);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<unknown>(null);
  // The bill named in the address, when it takes a second detail to open it.
  const [lockedRef, setLockedRef] = useState('');
  const [payingId, setPayingId] = useState<number | null>(null);
  const [payMsg, setPayMsg] = useState('');
  const [payErr, setPayErr] = useState('');
  const [contestBill, setContestBill] = useState<PublicBill | null>(null);
  const payMsgRef = useRef<HTMLDivElement>(null);
  const lookups = useRef(0);
  useViewFocus(contestBill?.id);

  /** The bills these details open, or null when a newer lookup has started. */
  const fetchBills = async (term: string, detail: string) => {
    const seq = ++lookups.current;
    const params = new URLSearchParams({ q: term });
    if (detail) params.set('verify', detail);
    const r = await publicRequest(`/api/payments/bills/public-lookup?${params}`);
    const data = await r.json().catch(() => (r.ok ? [] : {}));
    if (seq !== lookups.current) return null;
    if (!r.ok) throw new ApiError(formatApiError(data, 'Lookup failed'), r.status, data?.detail);
    const list: PublicBill[] = Array.isArray(data) ? data : [];
    return billType ? list.filter((b) => b.bill_type === billType) : list;
  };

  const showBills = (found: PublicBill[], term: string, detail: string) => {
    setSearched({ term, proof: detail });
    setResults(found);
    announce(found.length ? countFound(found.length, 'bill') : `No matching bills, citations, or fees found for "${term}".`);
  };

  /**
   * Open the bill named in the address without asking again. The server shows it only to its signed-in owner, or
   * with the detail this tab kept when it left for the payment page; anyone else is asked for the detail.
   */
  const openNamedBill = async (ref: string) => {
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

  const { paymentsEnabled, externalPaymentUrl } = useOpenedAddress({ openNamedBill, setPayMsg, setPayErr });

  const lookup = async (e: FormEvent<HTMLFormElement>) => {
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
  const proofFor = (b: PublicBill) => (
    searched.term.toUpperCase() === String(b.reference_number || '').toUpperCase() ? searched.proof : (b.account_number || '')
  );

  const startPay = async (bill: PublicBill) => {
    const amount = `${formatCents(remainingCents(bill))}`;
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
            setPayMsg(`Hearing/contest request sent for ${contestBill.reference_number}. The city will reply to the contact details you gave. ${receiptNote(updated.receipt_held_back)}`.trim());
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
      <p className="muted flush-top">
        {words.intro}
      </p>
      {payMsg && <div ref={payMsgRef} tabIndex={-1} className="ok-msg gap-below" role="status">{payMsg}</div>}
      {payErr && <div className="error-msg gap-below" role="alert">{payErr}</div>}
      <form onSubmit={lookup} className="form-stack gap-below">
        <div className="field-row">
          <Field label="Account # or Reference / Citation #" hint="Printed on your bill or citation." required>
            <input name="q" maxLength={64} value={query} onChange={(e) => setQuery(e.target.value)} />
          </Field>
          <Field label={words.proof} hint={words.hint}>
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
        <BillResults
          results={results}
          citationsOnly={billType === 'citation'}
          searched={searched}
          proofFor={proofFor}
          me={me}
          canContest={canContest}
          paymentsEnabled={paymentsEnabled}
          externalPaymentUrl={externalPaymentUrl}
          payingId={payingId}
          onPay={startPay}
          onContest={setContestBill}
        />
      )}
    </div>
  );
}
