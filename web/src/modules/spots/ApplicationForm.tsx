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
import RequiredMark from '../../core/RequiredMark.jsx';
import AddressPicker from '../../core/AddressPicker.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import Field from '../../core/Field.jsx';
import Form from '../../core/Form.jsx';
import FormError from '../../core/FormError.jsx';
import SpotAnswerFields from './SpotAnswerFields.jsx';
import { formatCents } from '../../core/money.js';
import type { ReactNode, Ref } from 'react';
import type { SavedAddress } from '../../core/savedAddresses.js';
import type { PublicSpotBooking, ShownSpotOrder } from './types.js';
import type { DetailsAppForm } from './useSpotForms.js';
import FileInput from '../../core/FileInput.jsx';

/** What the city asks before it takes payment for the held spots. `error` is about the buttons beside the form. */
export default function ApplicationForm({ me = null, order, form, busy, error, headingRef, clock, onRelease }: {
  me?: { addresses?: SavedAddress[] } | null;
  order: ShownSpotOrder;
  form: DetailsAppForm;
  busy: boolean;
  error: unknown;
  headingRef: Ref<HTMLHeadingElement>;
  clock: ReactNode;
  onRelease: () => void;
}) {
  const { period, bookings } = order;
  const [answers, address, file] = useWatch({ control: form.control, name: ['answers', 'address', 'file'] });
  const name = (b: PublicSpotBooking) => `${b.map_name}, spot ${b.spot_label}`;

  return (
    <Form of={form} className="form-stack spot-application" aria-label="Finish your reservation">
      <h3 ref={headingRef}>Your details</h3>
      {clock}
      {period.fields.length === 0 && <ul>{bookings.map((b) => <li key={b.id}>{name(b)} ({formatCents(b.price_cents)})</li>)}</ul>}
      {period.fields.length > 0 && bookings.map((b, i) => (
        <fieldset key={b.id} className="form-section">
          <legend>{name(b)} ({formatCents(b.price_cents)})</legend>
          <SpotAnswerFields
            id={b.id}
            fields={period.fields}
            values={answers[b.spot_id]}
            onChange={(values) => form.set('answers', { ...answers, [b.spot_id]: values })}
            above={i > 0 ? { label: name(bookings[i - 1]), values: answers[bookings[i - 1].spot_id] } : null}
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
          value={address}
          onChange={(text) => form.set('address', text)}
          onPrefill={(text) => form.prefill({ address: text })}
        />
      )}
      {period.attachment_required && (
        <Field label={period.attachment_label || 'Required document'}
          required={!order.details_complete && !file}
          hint={file ? `We will use ${file.name} unless you choose another file.` : order.details_complete ? 'We have your file. Choose another only to replace it.' : undefined}
        >
          {/* Not registered: the file outlasts this box, which is drawn anew after each step. */}
          <FileInput name="file" kind="spot_application" onChange={(e) => form.set('file', e.target.files?.[0] || null)} />
        </Field>
      )}
      {period.waiver_text.trim() && (
        <div>
          <div className="agreement-text" role="region" aria-label="Agreement" tabIndex={0}>{period.waiver_text}</div>
          <label className="check">
            <input type="checkbox" required {...form.register('waiver_accepted')} />
            <span>I accept this agreement<RequiredMark /></span>
          </label>
        </div>
      )}
      <FormError error={error} />
      <div className="form-actions">
        <BusyButton type="submit" className="btn primary" busy={busy}>Continue</BusyButton>
        <BusyButton className="btn" busy={busy} onClick={onRelease}>Release these spots</BusyButton>
      </div>
    </Form>
  );
}
