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
import { formatDateOnly } from '../../../core/api.js';
import BusyButton from '../../../core/BusyButton.jsx';
import Field from '../../../core/Field.jsx';
import FormError from '../../../core/FormError.jsx';
import RequestAccessibleVersionButton from '../../../core/RequestAccessibleVersionButton.jsx';
import { responseFileTitle } from '../responseFile.js';
import { NO_REPLY, type useFoiaRequest } from './useFoiaRequest.js';
import StatusLookup from '../../../core/StatusLookup.jsx';
import SentConfirmation from '../../../core/SentConfirmation.jsx';
import type { ChangeEvent } from 'react';
import type { UserPayload } from '../../../core/types.js';
import { receiptNote } from '../../../core/receiptNote.js';
import { useLinkedHeading } from '../../../core/useLinkedHeading.js';
import { EMAIL_LENGTH, PHONE_LENGTH } from '../../../core/contactLimits.js';

type Foia = ReturnType<typeof useFoiaRequest>;

function FoiaRequestForm({ foia, lawName }: { foia: Foia; lawName: string }) {
  const { foiaForm, setFoiaForm, foiaErr, foiaSubmitting, foiaResult, submitFoia } = foia;
  const set = (key: keyof Foia['foiaForm']) => (e: ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => { const { value } = e.target; setFoiaForm((f) => ({ ...f, [key]: value })); };
  const noReply = !foiaForm.requester_email.trim() && !foiaForm.requester_phone.trim();

  return (
    <form className="form-stack" onSubmit={submitFoia}>
      <h2 className="panel-title">Request a Public Record{lawName ? ` (${lawName})` : ''}</h2>
      <fieldset className="form-section">
        <legend>What you are asking for</legend>
        <Field label="Records Subject" required hint="A few words, such as “2025 road paving contracts”.">
          <input id="foia-req-subject" name="subject" maxLength={300} value={foiaForm.subject} onChange={set('subject')} />
        </Field>
        <Field label="Details / Date Range" hint="Optional. Dates, names, addresses or departments that narrow the search.">
          <textarea id="foia-req-details" name="description" rows={4} maxLength={5000} value={foiaForm.description} onChange={set('description')} />
        </Field>
      </fieldset>
      <fieldset className="form-section">
        <legend>How to reach you</legend>
        <p className="field-hint">All of this is optional.</p>
        <Field label="Your Name (optional)">
          <input id="foia-req-name" name="requester_name" autoComplete="name" maxLength={200} value={foiaForm.requester_name} onChange={set('requester_name')} />
        </Field>
        <div className="field-row">
          <Field label="Email (optional)">
            <input id="foia-req-email" name="requester_email" type="email" autoComplete="email" maxLength={EMAIL_LENGTH} value={foiaForm.requester_email} onChange={set('requester_email')} />
          </Field>
          <Field label="Phone (optional)">
            <input id="foia-req-phone" name="requester_phone" type="tel" autoComplete="tel" maxLength={PHONE_LENGTH} value={foiaForm.requester_phone} onChange={set('requester_phone')} />
          </Field>
        </div>
        <p className="field-hint" id="foia-reply-note">
          {noReply
            ? NO_REPLY
            : 'Used only to answer this request.'}
        </p>
      </fieldset>
      <FormError
        error={foiaErr}
        fields={{ requester_name: 'foia-req-name', requester_email: 'foia-req-email', requester_phone: 'foia-req-phone', subject: 'foia-req-subject', description: 'foia-req-details' }}
      />
      {foiaResult && (
        <SentConfirmation key={foiaResult.request_number} heading={<>Request received. Your request number is <span className="reference">{foiaResult.request_number}</span></>}>
          <p>Target Response Date: <strong>{formatDateOnly(foiaResult.due_date)}</strong></p>
          <p>
            {foiaResult.noReply
              ? 'Write the number down now. You gave no contact details, so it is the only way to see the answer and download your records. It is already filled in below.'
              : 'Keep the number: it is how you check on this request. It is already filled in below.'}
          </p>
          {foiaResult.receipt_held_back && <p>{receiptNote(true, foiaForm.requester_email)}</p>}
        </SentConfirmation>
      )}
      <div className="form-actions">
        <BusyButton type="submit" className="btn primary" busy={foiaSubmitting}>{foiaSubmitting ? 'Submitting…' : 'Submit Request'}</BusyButton>
      </div>
    </form>
  );
}

function FoiaStatusLookup({ foia: { lookup, linkedNumber }, me }: { foia: Foia; me?: UserPayload | null }) {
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

export default function FoiaPanel({ foia, me = null, lawName = '' }: { foia: Foia; me?: UserPayload | null; lawName?: string }) {
  return (
    <div className="surface box-pad stack-lg gap-below">
      <FoiaRequestForm foia={foia} lawName={lawName} />
      <FoiaStatusLookup foia={foia} me={me} />
    </div>
  );
}
