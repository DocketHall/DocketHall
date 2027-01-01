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
import { useWatch } from 'react-hook-form';
import PointPicker from '../../../core/PointPicker.jsx';
import AddressPicker from '../../../core/AddressPicker.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import Field from '../../../core/Field.jsx';
import Form from '../../../core/Form.jsx';
import StatusLookup from '../../../core/StatusLookup.jsx';
import SentConfirmation from '../../../core/SentConfirmation.jsx';
import type { Resident } from '../types.js';
import { announce } from '../../../core/announce.js';
import { pinLocation } from './pinLocation.js';
import type { useRequestLookup, useServiceRequest } from './useServiceRequest.js';
import { receiptNote } from '../../../core/receiptNote.js';
import { useLinkedHeading } from '../../../core/useLinkedHeading.js';
import FileInput from '../../../core/FileInput.jsx';
import { EMAIL_LENGTH } from '../../../core/contactLimits.js';

const CATEGORIES = [
  ['Pothole / Street', 'Pothole / Street'],
  ['Streetlight', 'Streetlight Outage'],
  ['Water / Sewer', 'Water / Sewer'],
  ['Snow / Brush', 'Snow / Brush'],
  ['Parks / Facilities', 'Parks / Facilities'],
  ['Other', 'Other'],
];

/** `linkedNumber` is the request that an emailed link names. */
export function ServiceRequestTracker({ lookup, linkedNumber }: { lookup: ReturnType<typeof useRequestLookup>; linkedNumber: string }) {
  const heading = useLinkedHeading(linkedNumber);
  return (
    <StatusLookup
      className="card"
      lookup={lookup}
      heading={<h2 ref={heading} tabIndex={-1}>Check on a 311 request</h2>}
      label="Track 311 Work Order #"
      hint="The number you were given when you sent the request, such as WO-2026-0001-1A2B3C4D."
      kind="work_order_status"
      about={(found) => [found.category, found.assigned_crew].filter(Boolean).join(' · ')}
    >
      {(found) => found.completion_notes && <p className="preserve-lines">The city’s answer: {found.completion_notes}</p>}
    </StatusLookup>
  );
}

export default function ServiceRequestForm({ form, sent, me = null }: ReturnType<typeof useServiceRequest> & { me?: Resident | null }) {
  const [showMap, setShowMap] = useState(false);
  const [location, latitude, longitude, email] = useWatch({ control: form.control, name: ['location', 'latitude', 'longitude', 'reporter_email'] });
  const [lat, lon] = [latitude, longitude].map((text) => (text.trim() ? Number(text) : NaN));
  const point = Number.isFinite(lat) && Number.isFinite(lon) ? { lat, lon } : null;
  const chooseLocation = (at: { lat: number; lon: number }) => {
    form.set('latitude', at.lat.toFixed(6));
    form.set('longitude', at.lon.toFixed(6));
    announce('The map location was added to the form.');
  };

  return (
    <Form
      of={form}
      className="card form-stack"
      fields={{ description: 'pub-311-desc', reporter_email: 'pub-311-email', reporter_name: 'pub-311-name', latitude: 'pub-311-lat', longitude: 'pub-311-lng' }}
    >
      <h2>Request a City Service (311)</h2>
      <p className="form-intro">
        For potholes, streetlights, parks, trails and other city property. For a problem on someone’s property, such as noise or an unkept yard, use File a Code Complaint instead.
      </p>
      <fieldset className="form-section">
        <legend>What needs attention</legend>
        <Field label="Category">
          <select id="pub-311-category" {...form.register('category')}>
            {CATEGORIES.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
          </select>
        </Field>
        <Field label="Maintenance Issue Description" required hint="What is wrong, and anything that helps a crew find it.">
          <textarea id="pub-311-desc" rows={4} maxLength={5000} {...form.register('description')} />
        </Field>
        <AddressPicker
          me={me}
          prefill={false}
          label="Location / Nearest Address"
          hint="A street address or the nearest corner. If there is none, add a map location below. Without either, a crew may not be able to find it."
          name="location"
          value={location}
          onChange={(text) => form.set('location', text)}
        />
        <div className="stack">
          <p className="field-hint">
            Mark the spot, such as one on a trail with no street address. Your device asks before it shares where you are,
            and the map comes from OpenStreetMap.
          </p>
          <div className="actions">
            <button type="button" className="btn" onClick={() => pinLocation(form)}>Use My Location</button>
            <button type="button" className="btn" aria-expanded={showMap} onClick={() => setShowMap((v) => !v)}>
              {showMap ? 'Hide Map' : 'Choose on a Map'}
            </button>
          </div>
          {showMap && <PointPicker point={point} onPick={chooseLocation} />}
          {point && <p className="flush" role="status">Map location chosen: {lat.toFixed(5)}, {lon.toFixed(5)}</p>}
        </div>
        <details open={Boolean(latitude || longitude) || undefined}>
          <summary className="disclosure text-link">Type coordinates instead</summary>
          <div className="field-row short gap-above">
            <Field label="Latitude (optional)" hint="For example 45.068000">
              <input id="pub-311-lat" inputMode="decimal" {...form.register('latitude')} />
            </Field>
            <Field label="Longitude (optional)" hint="For example -92.971000">
              <input id="pub-311-lng" inputMode="decimal" {...form.register('longitude')} />
            </Field>
          </div>
        </details>
        <Field label="Photo (optional)" hint="One picture. Only city staff see it. The place and camera saved in it are removed.">
          <FileInput id="pub-311-photo" kind="work_order_photo" {...form.register('photo')} />
        </Field>
      </fieldset>
      <fieldset className="form-section">
        <legend>About you</legend>
        <p className="field-hint">
          {email.trim()
            ? 'Used only to answer this request or ask you a question about it.'
            : 'Optional. If you leave the email empty, we cannot reply to you or ask you a question.'}
        </p>
        <div className="field-row">
          <Field label="Your Name (optional)">
            <input id="pub-311-name" autoComplete="name" maxLength={200} {...form.register('reporter_name')} />
          </Field>
          <Field label="Email (optional)">
            <input id="pub-311-email" type="email" autoComplete="email" maxLength={EMAIL_LENGTH} {...form.register('reporter_email')} />
          </Field>
        </div>
      </fieldset>
      {sent && (
        <SentConfirmation key={sent.work_order_number} heading={<>Request sent. Your work order number is <span className="reference">{sent.work_order_number}</span></>}>
          <p>
            For: {sent.category}. Keep the number: it is how you check on this request. It is already filled in below.
          </p>
          {sent.receipt_held_back && <p>{receiptNote(true, email)}</p>}
          {sent.photoError && <p className="error-msg">Your request was sent, but the photo was not added: {sent.photoError}</p>}
        </SentConfirmation>
      )}
      <div className="form-actions">
        <BusyButton type="submit" className="btn primary" busy={form.busy}>{form.busy ? 'Submitting…' : 'Submit 311 Request'}</BusyButton>
      </div>
    </Form>
  );
}
