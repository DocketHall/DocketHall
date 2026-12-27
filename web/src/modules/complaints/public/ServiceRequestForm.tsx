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
import PointPicker from '../../../core/PointPicker.jsx';
import AddressPicker from '../../../core/AddressPicker.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import Field from '../../../core/Field.jsx';
import FormError from '../../../core/FormError.jsx';
import SentConfirmation from '../../../core/SentConfirmation.jsx';
import type { Resident } from '../types.js';
import type { ChangeEvent } from 'react';
import type { useServiceRequest } from './useServiceRequest.js';
import { receiptNote } from '../../../core/receiptNote.js';
import { useLinkedHeading } from '../../../core/useLinkedHeading.js';
import { UPLOAD_TYPES } from '../../../core/uploadTypes.js';
import { inWords } from '../../../core/words.js';
import { EMAIL_LENGTH } from '../../../core/contactLimits.js';

type Service = ReturnType<typeof useServiceRequest>;

const CATEGORIES = [
  ['Pothole / Street', 'Pothole / Street'],
  ['Streetlight', 'Streetlight Outage'],
  ['Water / Sewer', 'Water / Sewer'],
  ['Snow / Brush', 'Snow / Brush'],
  ['Parks / Facilities', 'Parks / Facilities'],
  ['Other', 'Other'],
];

/** Its own form, so that Enter in the number box checks the status and never files a request. */
function ServiceRequestTracker({ service }: { service: Service }) {
  const { woLookupNum, setWoLookupNum, woLookupRes, woLookupErr, woLookupBusy, lookUpRequest, linkedNumber } = service;
  const heading = useLinkedHeading(linkedNumber);

  return (
    <form className="card form-stack" onSubmit={lookUpRequest} noValidate>
      <h2 ref={heading} tabIndex={-1}>Check on a 311 request</h2>
      <Field label="Track 311 Work Order #" hint="The number you were given when you sent the request, such as WO-2026-0001-1A2B3C4D.">
        <input id="pub-311-track" name="work_order_number" autoComplete="off" spellCheck={false} maxLength={64} value={woLookupNum} onChange={(e) => setWoLookupNum(e.target.value)} />
      </Field>
      <FormError error={woLookupErr} fields={{ work_order_number: 'pub-311-track' }} />
      <div className="form-actions">
        <BusyButton type="submit" className="btn" busy={woLookupBusy}>{woLookupBusy ? 'Checking…' : 'Check 311 Status'}</BusyButton>
      </div>
      {woLookupRes && (
        <div className="form-success">
          <p>
            <span className="reference">{woLookupRes.work_order_number}</span>: {inWords('work_order_status', woLookupRes.status)}
            {' '}({woLookupRes.category}{woLookupRes.assigned_crew ? ` · ${woLookupRes.assigned_crew}` : ''})
          </p>
          {woLookupRes.completion_notes && <p className="preserve-lines">The city’s answer: {woLookupRes.completion_notes}</p>}
        </div>
      )}
    </form>
  );
}

export default function ServiceRequestForm({ service, me = null }: { service: Service; me?: Resident | null }) {
  const { woForm, setWoForm, woDone, woErr, woSubmitting, submitRequest, pinLocation, chooseLocation, setPhoto, photoBox } = service;
  const [showMap, setShowMap] = useState(false);
  const [lat, lon] = [woForm.latitude, woForm.longitude].map((text) => (text.trim() ? Number(text) : NaN));
  const point = Number.isFinite(lat) && Number.isFinite(lon) ? { lat, lon } : null;
  const set = (key: keyof Service['woForm']) => (e: ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => { const { value } = e.target; setWoForm((f) => ({ ...f, [key]: value })); };

  return (
    <>
      <form className="card form-stack" onSubmit={submitRequest}>
        <h2>Request a City Service (311)</h2>
        <p className="form-intro">
          For potholes, streetlights, parks, trails and other city property. For a problem on someone’s property, such as noise or an unkept yard, use File a Code Complaint instead.
        </p>
        <fieldset className="form-section">
          <legend>What needs attention</legend>
          <Field label="Category">
            <select id="pub-311-category" name="category" value={woForm.category} onChange={set('category')}>
              {CATEGORIES.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
            </select>
          </Field>
          <Field label="Maintenance Issue Description" required hint="What is wrong, and anything that helps a crew find it.">
            <textarea id="pub-311-desc" name="description" rows={4} maxLength={5000} value={woForm.description} onChange={set('description')} />
          </Field>
          <AddressPicker
            me={me}
            prefill={false}
            label="Location / Nearest Address"
            hint="A street address or the nearest corner. If there is none, add a map location below. Without either, a crew may not be able to find it."
            name="location"
            value={woForm.location}
            onChange={(location) => setWoForm((f) => ({ ...f, location }))}
          />
          <div className="stack">
            <p className="field-hint">
              Mark the spot, such as one on a trail with no street address. Your device asks before it shares where you are,
              and the map comes from OpenStreetMap.
            </p>
            <div className="actions">
              <button type="button" className="btn" onClick={pinLocation}>Use My Location</button>
              <button type="button" className="btn" aria-expanded={showMap} onClick={() => setShowMap((v) => !v)}>
                {showMap ? 'Hide Map' : 'Choose on a Map'}
              </button>
            </div>
            {showMap && <PointPicker point={point} onPick={chooseLocation} />}
            {point && <p className="flush" role="status">Map location chosen: {lat.toFixed(5)}, {lon.toFixed(5)}</p>}
          </div>
          <details open={Boolean(woForm.latitude || woForm.longitude) || undefined}>
            <summary className="disclosure text-link">Type coordinates instead</summary>
            <div className="field-row short gap-above">
              <Field label="Latitude (optional)" hint="For example 45.068000">
                <input id="pub-311-lat" name="latitude" inputMode="decimal" value={woForm.latitude} onChange={set('latitude')} />
              </Field>
              <Field label="Longitude (optional)" hint="For example -92.971000">
                <input id="pub-311-lng" name="longitude" inputMode="decimal" value={woForm.longitude} onChange={set('longitude')} />
              </Field>
            </div>
          </details>
          <Field label="Photo (optional)" hint="One picture, up to 8 MB. Only city staff see it. The place and camera saved in it are removed.">
            <input key={photoBox} id="pub-311-photo" name="photo" type="file" accept={UPLOAD_TYPES.workOrderPhoto} onChange={(e) => setPhoto(e.target.files?.[0] || null)} />
          </Field>
        </fieldset>
        <fieldset className="form-section">
          <legend>About you</legend>
          <p className="field-hint">
            {woForm.reporter_email.trim()
              ? 'Used only to answer this request or ask you a question about it.'
              : 'Optional. If you leave the email empty, we cannot reply to you or ask you a question.'}
          </p>
          <div className="field-row">
            <Field label="Your Name (optional)">
              <input id="pub-311-name" name="reporter_name" autoComplete="name" maxLength={200} value={woForm.reporter_name} onChange={set('reporter_name')} />
            </Field>
            <Field label="Email (optional)">
              <input id="pub-311-email" name="reporter_email" type="email" autoComplete="email" maxLength={EMAIL_LENGTH} value={woForm.reporter_email} onChange={set('reporter_email')} />
            </Field>
          </div>
        </fieldset>
        <FormError
          error={woErr}
          fields={{ description: 'pub-311-desc', reporter_email: 'pub-311-email', reporter_name: 'pub-311-name', latitude: 'pub-311-lat', longitude: 'pub-311-lng' }}
        />
        {woDone && (
          <SentConfirmation key={woDone.work_order_number} heading={<>Request sent. Your work order number is <span className="reference">{woDone.work_order_number}</span></>}>
            <p>
              For: {woDone.category}. Keep the number: it is how you check on this request. It is already filled in below.
            </p>
            {woDone.receipt_held_back && <p>{receiptNote(true, woForm.reporter_email)}</p>}
            {woDone.photoError && <p className="error-msg">Your request was sent, but the photo was not added: {woDone.photoError}</p>}
          </SentConfirmation>
        )}
        <div className="form-actions">
          <BusyButton type="submit" className="btn primary" busy={woSubmitting}>{woSubmitting ? 'Submitting…' : 'Submit 311 Request'}</BusyButton>
        </div>
      </form>
      <ServiceRequestTracker service={service} />
    </>
  );
}
