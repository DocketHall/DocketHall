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
import type { ChangeEvent, FormEvent } from 'react';
import BusyButton from '../../core/BusyButton.jsx';
import Field from '../../core/Field.jsx';
import FormError from '../../core/FormError.jsx';
import { centsToAmount, remainingCents } from '../../core/billPayments.js';
import { loadKnownContact, saveKnownContact } from '../../core/contactPrefill.js';
import { ApiError, formatApiError, validationError } from '../../core/http.js';
import { publicRequest } from '../../core/publicRequest.js';
import type { BillPayload } from '../../core/types.js';

/** A citation, as `/api/payments/public/bills` answers. */
type Citation = BillPayload & { description?: string };

/** What the person says, by the name of its field. */
type Answers = Record<'reason' | 'contact_email' | 'contact_phone', string>;

const NO_CONTACT = 'Enter an email address or a phone number, so the city can reply';

function checkAnswers({ reason, contact_email: email, contact_phone: phone }: Answers) {
  if (!reason) return validationError([{ loc: ['body', 'reason'], msg: 'Say why you are contesting the citation' }]);
  if (!email && !phone) {
    return validationError([{ loc: ['body', 'contact_email'], msg: NO_CONTACT }, { loc: ['body', 'contact_phone'], msg: '' }]);
  }
  return null;
}

/** One answer, with a way back to its field. */
function Answer({ label, value, onChange = undefined }: { label: string; value: string; onChange?: () => void }) {
  return (
    <div className="contest-answer">
      <dt>{label}</dt>
      <dd>{value || 'Not given'}</dd>
      {onChange && (
        <dd>
          <button type="button" className="btn sm" aria-label={`Change ${label.toLowerCase()}`} onClick={onChange}>Change</button>
        </dd>
      )}
    </div>
  );
}

/**
 * Contest a citation: the form, then a page to check the answers, then send. The answers are held here, so
 * going back to change one keeps the rest.
 *
 * `verify` is the second detail that opened the citation.
 */
export default function ContestCitation({ bill, verify, me = null, onClose, onContested }: {
  bill: Citation;
  verify: string;
  me?: { email?: string; phone?: string } | null;
  onClose: () => void;
  onContested: (bill: Citation) => void;
}) {
  const [answers, setAnswers] = useState<Answers>(() => {
    const { email, phone } = loadKnownContact(me);
    return { reason: '', contact_email: email, contact_phone: phone };
  });
  // `field` is the answer to change, when the form is opened again for one.
  const [{ step, field }, setView] = useState({ step: 'form', field: '' });
  const [error, setError] = useState<unknown>(null);
  const [sending, setSending] = useState(false);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const formRef = useRef<HTMLFormElement>(null);

  // FormError moves focus itself when an answer was refused.
  const hasError = Boolean(error);
  useEffect(() => {
    if (hasError) return;
    const control = field && formRef.current?.elements.namedItem(field);
    (control instanceof HTMLElement ? control : headingRef.current)?.focus();
  }, [step, field, hasError]);

  const set = (e: ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => {
    const { name, value } = e.target;
    setAnswers((prev) => ({ ...prev, [name]: value }));
  };
  const trimmed: Answers = {
    reason: answers.reason.trim(),
    contact_email: answers.contact_email.trim(),
    contact_phone: answers.contact_phone.trim(),
  };

  const change = (name: keyof Answers) => () => {
    setError(null);
    setView({ step: 'form', field: name });
  };

  const check = (e: FormEvent) => {
    e.preventDefault();
    const problem = checkAnswers(trimmed);
    setError(problem);
    if (!problem) setView({ step: 'check', field: '' });
  };

  const send = async () => {
    if (sending) return;
    setSending(true);
    setError(null);
    try {
      const r = await publicRequest('/api/payments/public/bills/contest', {
        method: 'POST',
        json: { reference_number: bill.reference_number, verify, ...trimmed },
      });
      const data = await r.json().catch(() => ({}));
      if (!r.ok) throw new ApiError(formatApiError(data, 'Your request could not be sent.'), r.status, data?.detail);
      saveKnownContact({ email: trimmed.contact_email, phone: trimmed.contact_phone });
      onContested(data);
    } catch (err) {
      // A refused answer is marked on its field.
      if (err instanceof ApiError && Array.isArray(err.detail)) setView({ step: 'form', field: '' });
      setError(err);
      setSending(false);
    }
  };

  if (step === 'check') {
    return (
      <div className="form-stack">
        <h2 ref={headingRef} tabIndex={-1}>Check your answers</h2>
        <p className="form-intro">You can contest a citation online only once, and you cannot change your request here after you send it.</p>
        <dl className="contest-answers">
          <Answer label="Citation" value={`${bill.reference_number}${bill.description ? `, ${bill.description}` : ''}`} />
          <Answer label="Amount owed" value={`$${centsToAmount(remainingCents(bill))}`} />
          <Answer label="Reason" value={trimmed.reason} onChange={change('reason')} />
          <Answer label="Email" value={trimmed.contact_email} onChange={change('contact_email')} />
          <Answer label="Phone" value={trimmed.contact_phone} onChange={change('contact_phone')} />
        </dl>
        <FormError error={error} />
        <div className="form-actions">
          <BusyButton type="button" className="btn primary" busy={sending} onClick={send}>{sending ? 'Sending…' : 'Send Request'}</BusyButton>
          <BusyButton type="button" className="btn" busy={sending} onClick={onClose}>Cancel</BusyButton>
        </div>
      </div>
    );
  }

  return (
    <form ref={formRef} className="form-stack" onSubmit={check}>
      <h2 ref={headingRef} tabIndex={-1}>Contest Citation {bill.reference_number}</h2>
      <Field label="Reason for Contest / Hearing Request" hint="Say why you are contesting this citation, or that you want a formal hearing." required>
        <textarea name="reason" maxLength={2000} value={answers.reason} onChange={set} />
      </Field>
      <fieldset className="form-section">
        <legend>How can the city reach you?</legend>
        <p className="field-hint">Give an email address or a phone number.</p>
        <div className="field-row">
          <Field label="Email">
            <input name="contact_email" type="email" autoComplete="email" maxLength={254} value={answers.contact_email} onChange={set} />
          </Field>
          <Field label="Phone">
            <input name="contact_phone" type="tel" autoComplete="tel" maxLength={40} value={answers.contact_phone} onChange={set} />
          </Field>
        </div>
      </fieldset>
      <FormError error={error} />
      <div className="form-actions">
        <button type="submit" className="btn primary">Continue</button>
        <button type="button" className="btn" onClick={onClose}>Cancel</button>
      </div>
    </form>
  );
}
