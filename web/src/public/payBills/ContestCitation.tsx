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
import { useWatch } from 'react-hook-form';
import { publicFetch } from '../../core/publicFetch.js';
import BusyButton from '../../core/BusyButton.jsx';
import Field from '../../core/Field.jsx';
import Form from '../../core/Form.jsx';
import FormError from '../../core/FormError.jsx';
import { NOT_SENT, useAppForm } from '../../core/form.js';
import { remainingCents } from '../../core/billPayments.js';
import { formatCents } from '../../core/money.js';
import ContactHint from '../../core/ContactHint.jsx';
import { loadKnownContact, saveKnownContact, useLateContact } from '../../core/contactPrefill.js';
import { ApiError, validationError } from '../../core/http.js';
import type { PublicBill } from './types.js';
import { EMAIL_LENGTH, PHONE_LENGTH } from '../../core/contactLimits.js';
import type { PublicBillOut } from '../../core/apiTypes/index.js';

/** What the person says, by the name of its field. */
type Answers = Record<'reason' | 'contact_email' | 'contact_phone', string>;

const trimmed = ({ reason, contact_email, contact_phone }: Answers): Answers => ({
  reason: reason.trim(), contact_email: contact_email.trim(), contact_phone: contact_phone.trim(),
});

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
  bill: PublicBill;
  verify: string;
  me?: { email?: string; phone?: string } | null;
  onClose: () => void;
  onContested: (bill: PublicBill) => void;
}) {
  const [known] = useState(() => loadKnownContact(me));
  // `field` is the answer to change, when the form is opened again for one.
  const [{ step, field }, setView] = useState({ step: 'form', field: '' });
  const form = useAppForm({
    values: { reason: '', contact_email: known.email, contact_phone: known.phone },
    // The first press only shows the answers to check.
    send: async (values) => {
      const answers = trimmed(values);
      if (!answers.reason) throw validationError([{ loc: ['body', 'reason'], msg: 'Say why you are contesting the citation' }]);
      if (step === 'form') {
        setView({ step: 'check', field: '' });
        return NOT_SENT;
      }
      try {
        return await publicFetch<PublicBillOut>('/api/payments/public/bills/contest', {
          body: { reference_number: bill.reference_number, verify, ...answers }, fallback: 'Your request could not be sent.',
        });
      } catch (err) {
        // A refused answer is marked on its field.
        if (err instanceof ApiError && Array.isArray(err.detail)) setView({ step: 'form', field: '' });
        throw err;
      }
    },
    done: (updated, values) => {
      const answers = trimmed(values);
      saveKnownContact({ email: answers.contact_email, phone: answers.contact_phone });
      onContested(updated);
    },
  });
  useLateContact(me, ({ email, phone }) => form.prefill({ contact_email: email, contact_phone: phone }));
  const [reason, email, phone] = useWatch({ control: form.control, name: ['reason', 'contact_email', 'contact_phone'] });
  const headingRef = useRef<HTMLHeadingElement>(null);

  // FormError moves focus itself when an answer was refused.
  const hasError = Boolean(form.error);
  useEffect(() => {
    if (hasError) return;
    const control = field && headingRef.current?.closest('form')?.elements.namedItem(field);
    (control instanceof HTMLElement ? control : headingRef.current)?.focus();
  }, [step, field, hasError]);

  const change = (name: keyof Answers) => () => {
    form.setError(null);
    setView({ step: 'form', field: name });
  };

  if (step === 'check') {
    return (
      <div className="form-stack">
        <h2 ref={headingRef} tabIndex={-1}>Check your answers</h2>
        <p className="form-intro">You can contest a citation online only once, and you cannot change your request here after you send it.</p>
        <dl className="contest-answers">
          <Answer label="Citation" value={`${bill.reference_number}${bill.description ? `, ${bill.description}` : ''}`} />
          <Answer label="Amount owed" value={`${formatCents(remainingCents(bill))}`} />
          <Answer label="Reason" value={reason.trim()} onChange={change('reason')} />
          <Answer label="Email" value={email.trim()} onChange={change('contact_email')} />
          <Answer label="Phone" value={phone.trim()} onChange={change('contact_phone')} />
        </dl>
        <FormError error={form.error} />
        <div className="form-actions">
          <BusyButton type="button" className="btn primary" busy={form.busy} onClick={() => form.submit()}>{form.busy ? 'Sending…' : 'Send Request'}</BusyButton>
          <BusyButton type="button" className="btn" busy={form.busy} onClick={onClose}>Cancel</BusyButton>
        </div>
      </div>
    );
  }

  return (
    <Form of={form} className="form-stack">
      <h2 ref={headingRef} tabIndex={-1}>Contest Citation {bill.reference_number}</h2>
      <Field label="Reason for Contest / Hearing Request" hint="Say why you are contesting this citation, or that you want a formal hearing." required>
        <textarea maxLength={2000} {...form.register('reason')} />
      </Field>
      <fieldset className="form-section">
        <legend>How can the city reach you?</legend>
        <ContactHint />
        <div className="field-row">
          <Field label="Email">
            <input type="email" autoComplete="email" maxLength={EMAIL_LENGTH} {...form.register('contact_email')} />
          </Field>
          <Field label="Phone">
            <input type="tel" autoComplete="tel" maxLength={PHONE_LENGTH} {...form.register('contact_phone')} />
          </Field>
        </div>
      </fieldset>
      <div className="form-actions">
        <BusyButton type="submit" className="btn primary" busy={false}>Continue</BusyButton>
        <button type="button" className="btn" onClick={onClose}>Cancel</button>
      </div>
    </Form>
  );
}
