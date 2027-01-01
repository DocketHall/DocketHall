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

import React from 'react';
import { useWatch } from 'react-hook-form';
import { formatDateOnly } from '../../../core/api.js';
import BusyButton from '../../../core/BusyButton.jsx';
import Field from '../../../core/Field.jsx';
import Form from '../../../core/Form.jsx';
import RequestAccessibleVersionButton from '../../../core/RequestAccessibleVersionButton.jsx';
import { responseFileTitle } from '../responseFile.js';
import { NO_REPLY, type useFoiaRequest } from './useFoiaRequest.js';
import StatusLookup from '../../../core/StatusLookup.jsx';
import SentConfirmation from '../../../core/SentConfirmation.jsx';
import type { UserPayload } from '../../../core/types.js';
import { receiptNote } from '../../../core/receiptNote.js';
import { useLinkedHeading } from '../../../core/useLinkedHeading.js';
import { EMAIL_LENGTH, PHONE_LENGTH } from '../../../core/contactLimits.js';

type Foia = ReturnType<typeof useFoiaRequest>;

function FoiaRequestForm({ form, sent, lawName }: Pick<Foia, 'form' | 'sent'> & { lawName: string }) {
  const [email, phone] = useWatch({ control: form.control, name: ['requester_email', 'requester_phone'] });
  const noReply = !email.trim() && !phone.trim();

  return (
    <Form of={form} className="form-stack">
      <h2 className="panel-title">Request a Public Record{lawName ? ` (${lawName})` : ''}</h2>
      <fieldset className="form-section">
        <legend>What you are asking for</legend>
        <Field label="Records Subject" required hint="A few words, such as “2025 road paving contracts”.">
          <input id="foia-req-subject" maxLength={300} {...form.register('subject')} />
        </Field>
        <Field label="Details / Date Range" hint="Optional. Dates, names, addresses or departments that narrow the search.">
          <textarea id="foia-req-details" rows={4} maxLength={5000} {...form.register('description')} />
        </Field>
      </fieldset>
      <fieldset className="form-section">
        <legend>How to reach you</legend>
        <p className="field-hint">All of this is optional.</p>
        <Field label="Your Name (optional)">
          <input id="foia-req-name" autoComplete="name" maxLength={200} {...form.register('requester_name')} />
        </Field>
        <div className="field-row">
          <Field label="Email (optional)">
            <input id="foia-req-email" type="email" autoComplete="email" maxLength={EMAIL_LENGTH} {...form.register('requester_email')} />
          </Field>
          <Field label="Phone (optional)">
            <input id="foia-req-phone" type="tel" autoComplete="tel" maxLength={PHONE_LENGTH} {...form.register('requester_phone')} />
          </Field>
        </div>
        <p className="field-hint" id="foia-reply-note">
          {noReply
            ? NO_REPLY
            : 'Used only to answer this request.'}
        </p>
      </fieldset>
      {sent && (
        <SentConfirmation key={sent.request_number} heading={<>Request received. Your request number is <span className="reference">{sent.request_number}</span></>}>
          <p>Target Response Date: <strong>{formatDateOnly(sent.due_date)}</strong></p>
          <p>
            {sent.noReply
              ? 'Write the number down now. You gave no contact details, so it is the only way to see the answer and download your records. It is already filled in below.'
              : 'Keep the number: it is how you check on this request. It is already filled in below.'}
          </p>
          {sent.receipt_held_back && <p>{receiptNote(true, sent.email)}</p>}
        </SentConfirmation>
      )}
      <div className="form-actions">
        <BusyButton type="submit" className="btn primary" busy={form.busy}>{form.busy ? 'Submitting…' : 'Submit Request'}</BusyButton>
      </div>
    </Form>
  );
}

function FoiaStatusLookup({ lookup, linkedNumber, me }: Pick<Foia, 'lookup' | 'linkedNumber'> & { me?: UserPayload | null }) {
  const heading = useLinkedHeading(linkedNumber);
  return (
    <StatusLookup
      className="divided"
      lookup={lookup}
      heading={<h2 className="panel-title" ref={heading} tabIndex={-1}>Check on a request</h2>}
      label="Track public records request number"
      hint="The number you were given, such as PRR-2026-0001-1A2B3C4D5E6F."
      kind="records_request_status"
      about={(found) => `Due ${formatDateOnly(found.due_date, '—')}`}
    >
      {(found) => (
        <>
          {found.fee_estimate && <p>Estimated fee: {found.fee_estimate}</p>}
          {found.response_notes && <p className="preserve-lines">The city’s answer: {found.response_notes}</p>}
          {found.fulfillment_filename && (found.status === 'ready' || found.status === 'fulfilled') && (
            <p>
              <a href={`/api/records/requests/public-download/${encodeURIComponent(found.request_number)}`} target="_blank" rel="noreferrer">
                Download {found.fulfillment_filename}<span className="sr-only"> (opens in new tab)</span>
              </a>{' '}
              <RequestAccessibleVersionButton documentTitle={responseFileTitle(found)} documentUrl="/records" me={me} />
            </p>
          )}
        </>
      )}
    </StatusLookup>
  );
}

export default function FoiaPanel({ foia: { form, sent, lookup, linkedNumber }, me = null, lawName = '' }: { foia: Foia; me?: UserPayload | null; lawName?: string }) {
  return (
    <div className="surface box-pad stack-lg gap-below">
      <FoiaRequestForm form={form} sent={sent} lawName={lawName} />
      <FoiaStatusLookup lookup={lookup} linkedNumber={linkedNumber} me={me} />
    </div>
  );
}
