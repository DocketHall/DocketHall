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

import React, { useState } from 'react';
import AddressPicker from '../../core/AddressPicker.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import Field from '../../core/Field.jsx';
import FormError from '../../core/FormError.jsx';
import { validationError } from '../../core/http.js';
import SpotAnswerFields from './SpotAnswerFields.jsx';
import { formatCents } from '../../core/money.js';
import type { Dispatch, FormEvent, ReactNode, Ref, SetStateAction } from 'react';
import type { SavedAddress } from '../../core/savedAddresses.js';
import type { PublicSpotBooking, ShownSpotOrder, SpotDraft } from './types.js';
import { UPLOAD_TYPES } from '../../core/uploadTypes.js';

const MAX_FILE_BYTES = 8 * 1024 * 1024;

/** What the city asks before it takes payment for the held spots. `draft` lives in the page, so it outlasts a hold. */
export default function ApplicationForm({ me = null, order, draft, setDraft, busy, error, headingRef, clock, onSubmit, onRelease }: {
  me?: { addresses?: SavedAddress[] } | null;
  order: ShownSpotOrder;
  draft: SpotDraft;
  setDraft: Dispatch<SetStateAction<SpotDraft>>;
  busy: boolean;
  error: unknown;
  headingRef: Ref<HTMLHeadingElement>;
  clock: ReactNode;
  onSubmit: () => void;
  onRelease: () => void;
}) {
  const { period, bookings } = order;
  const [tooBig, setTooBig] = useState<Error | null>(null);
  const set = (patch: Partial<SpotDraft>) => setDraft((d) => ({ ...d, ...patch }));
  const name = (b: PublicSpotBooking) => `${b.map_name}, spot ${b.spot_label}`;

  function submit(e: FormEvent) {
    e.preventDefault();
    const refused = Boolean(draft.file && draft.file.size > MAX_FILE_BYTES);
    setTooBig(refused ? validationError([{ loc: ['body', 'file'], msg: 'The file must be 8 MB or smaller' }]) : null);
    if (!refused) onSubmit();
  }

  return (
    <form className="form-stack spot-application" onSubmit={submit} aria-label="Finish your reservation">
      <h3 ref={headingRef}>Your details</h3>
      {clock}
      {period.fields.length === 0 && <ul>{bookings.map((b) => <li key={b.id}>{name(b)} ({formatCents(b.price_cents)})</li>)}</ul>}
      {period.fields.length > 0 && bookings.map((b, i) => (
        <fieldset key={b.id} className="form-section">
          <legend>{name(b)} ({formatCents(b.price_cents)})</legend>
          <SpotAnswerFields
            id={b.id}
            fields={period.fields}
            values={draft.answers[b.spot_id]}
            onChange={(values) => setDraft((d) => ({ ...d, answers: { ...d.answers, [b.spot_id]: values } }))}
            above={i > 0 ? { label: name(bookings[i - 1]), values: draft.answers[bookings[i - 1].spot_id] } : null}
          />
        </fieldset>
      ))}
      {period.address_required && (
        <AddressPicker
          me={me}
          use="mailing"
          question="Your address"
          label="Address"
          required
          maxLength={256}
          name="address"
          value={draft.address}
          onChange={(address) => set({ address })}
        />
      )}
      {period.attachment_required && (
        <Field label={period.attachment_label || 'Required document'}
          required={!order.details_complete && !draft.file}
          hint={`PDF or photo, 8 MB or smaller.${draft.file ? ` We will use ${draft.file.name} unless you choose another file.` : order.details_complete ? ' We have your file. Choose another only to replace it.' : ''}`}
        >
          <input name="file" type="file" accept={UPLOAD_TYPES.spotApplication} onChange={(e) => set({ file: e.target.files?.[0] || null })} />
        </Field>
      )}
      {period.waiver_text.trim() && (
        <div>
          <div className="spot-waiver" role="region" aria-label="Agreement" tabIndex={0}>{period.waiver_text}</div>
          <label className="check">
            <input type="checkbox" name="waiver_accepted" required checked={draft.accepted} onChange={(e) => set({ accepted: e.target.checked })} />
            <span>I accept this agreement (required)</span>
          </label>
        </div>
      )}
      <FormError error={tooBig || error} />
      <div className="form-actions">
        <BusyButton type="submit" className="btn primary" busy={busy}>Continue</BusyButton>
        <BusyButton className="btn" busy={busy} onClick={onRelease}>Release these spots</BusyButton>
      </div>
    </form>
  );
}
