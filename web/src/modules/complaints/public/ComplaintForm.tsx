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
import OrdinancePresets from '../OrdinancePresets.jsx';
import type { useOrdinancePresets } from '../useOrdinancePresets.js';
import AddressPicker from '../../../core/AddressPicker.jsx';
import { todayIso } from '../../../core/api.js';
import BusyButton from '../../../core/BusyButton.jsx';
import Field from '../../../core/Field.jsx';
import Form from '../../../core/Form.jsx';
import { EvidencePrivacy } from '../EvidenceUpload.jsx';
import SentConfirmation from '../../../core/SentConfirmation.jsx';
import type { Resident } from '../types.js';
import { pinLocation } from './pinLocation.js';
import type { ComplaintAppForm, useComplaintFiling } from './useComplaintFiling.js';
import { receiptNote } from '../../../core/receiptNote.js';
import FileInput from '../../../core/FileInput.jsx';
import { EMAIL_LENGTH, PHONE_LENGTH } from '../../../core/contactLimits.js';

type Filing = ReturnType<typeof useComplaintFiling>;

/** Sends the reader to sign in or register, then back to `path`. */
export type RequireAuth = (path: string, register: boolean, message: string) => void;

function IncidentFields({ form, ordinances, me }: { form: ComplaintAppForm; ordinances: ReturnType<typeof useOrdinancePresets>; me?: Resident | null }) {
  const address = useWatch({ control: form.control, name: 'subject_property_address' });
  return (
    <fieldset className="form-section">
      <legend>What happened</legend>
      <Field label="Specific Conduct Complained About" required hint="Say what you saw, where, and any contact you have already had about it. These words are published exactly as typed in the public Complaint Log Book once staff start work on the complaint or close it, so leave out your name and anything that identifies you.">
        <textarea id="pub-complaint-conduct" rows={6} maxLength={5000} {...form.register('conduct_description')} />
      </Field>
      <AddressPicker
        me={me}
        prefill={false}
        label="Property / Location Involved"
        hint="A street address or the nearest corner."
        name="subject_property_address"
        value={address}
        onChange={(text) => form.set('subject_property_address', text)}
      />
      <div className="field-row">
        <Field label="Date Observed" hint="Today or earlier.">
          <input id="pub-complaint-date" className="input" type="date" max={todayIso()} {...form.register('date_observed')} />
        </Field>
      </div>
      <div className="field-row">
        <Field label="People Involved (if known)">
          <input className="input" maxLength={200} {...form.register('subject_person_name')} />
        </Field>
        <Field label="Ordinance Provision (if known)">
          <input className="input" list="pub-ord-presets" maxLength={200} {...form.register('ordinance_section')} />
        </Field>
      </div>
      <OrdinancePresets id="pub-ord-presets" ordinances={ordinances} />
      <LocationFields form={form} />
    </fieldset>
  );
}

function LocationFields({ form }: { form: ComplaintAppForm }) {
  const position = useWatch({ control: form.control, name: ['latitude', 'longitude'] });
  return (
    <details open={position.some(Boolean) || undefined}>
      <summary className="disclosure text-link">Add a map location (optional)</summary>
      <div className="stack gap-above">
        <p className="field-hint">Use this when there is no street address, such as a spot in a park. Your device will ask before it shares where you are.</p>
        <div className="form-actions">
          <button type="button" className="btn" onClick={() => pinLocation(form)}>Pin My GPS Location</button>
        </div>
        <div className="field-row short">
          <Field label="Latitude (optional)" hint="For example 45.068000">
            <input id="pub-complaint-lat" inputMode="decimal" {...form.register('latitude')} />
          </Field>
          <Field label="Longitude (optional)" hint="For example -92.971000">
            <input id="pub-complaint-lng" inputMode="decimal" {...form.register('longitude')} />
          </Field>
        </div>
      </div>
    </details>
  );
}

function ComplainantFields({ form, me }: { form: ComplaintAppForm; me?: Resident | null }) {
  const [anonymous, email, phone, address] = useWatch({
    control: form.control, name: ['is_anonymous', 'complainant_email', 'complainant_phone', 'complainant_address'],
  });
  const noReply = anonymous || (!email.trim() && !phone.trim());
  return (
    <fieldset className="form-section">
      <legend>About you</legend>
      <p className="field-hint">Confidential: your details are never shown in the public log.</p>
      <label className="check">
        <input type="checkbox" {...form.register('is_anonymous')} />
        <span>File anonymously (accepted at staff discretion)</span>
      </label>
      <label className="check">
        <input type="checkbox" {...form.register('is_real_property_complaint')} />
        <span>Complaint involves the use of real property (confidential complainant protection)</span>
      </label>
      {!anonymous && (
        <>
          <div className="field-row">
            <Field label="Your Name (Private)">
              <input className="input" autoComplete="name" maxLength={200} {...form.register('complainant_name')} />
            </Field>
            <Field label="Email (Private)">
              <input id="pub-complaint-email" className="input" type="email" autoComplete="email" maxLength={EMAIL_LENGTH} {...form.register('complainant_email')} />
            </Field>
          </div>
          <div className="field-row">
            <Field label="Phone (Private)">
              <input className="input" type="tel" autoComplete="tel" maxLength={PHONE_LENGTH} {...form.register('complainant_phone')} />
            </Field>
          </div>
          <AddressPicker
            me={me}
            use="mailing"
            question="Your address (private)"
            label="Your Address (Private)"
            name="complainant_address"
            value={address}
            onChange={(text) => form.set('complainant_address', text)}
            onPrefill={(text) => form.prefill({ complainant_address: text })}
          />
        </>
      )}
      {noReply && <p className="field-hint">You can send this with no contact details, but then we cannot reply to you or ask you a question.</p>}
    </fieldset>
  );
}

/** `heading` is left out on a page that already has this title. */
export default function ComplaintForm({ me, onRequireAuth, form, filed, ordinances, heading = 'File a Code Complaint' }: {
  me?: Resident | null;
  onRequireAuth?: RequireAuth;
  form: ComplaintAppForm;
  /** The complaint just filed from this form. */
  filed: Filing['filed'];
  ordinances: ReturnType<typeof useOrdinancePresets>;
  heading?: string;
}) {
  return (
    <Form
      of={form}
      className="card form-stack"
      fields={{ conduct_description: 'pub-complaint-conduct', complainant_email: 'pub-complaint-email', date_observed: 'pub-complaint-date', latitude: 'pub-complaint-lat', longitude: 'pub-complaint-lng' }}
    >
      {heading && <h2>{heading}</h2>}
      <p className="form-intro">
        Only the description is required. Filing is free.
        {!me && (
          <>
            {' '}To follow this later in My Reports,{' '}
            <button type="button" className="link-btn" onClick={() => onRequireAuth!('/app#my-complaints', false, 'Sign in or create an account to track your reports.')}>
              Sign in / Register
            </button>
            {' '}first.
          </>
        )}
      </p>
      <IncidentFields form={form} ordinances={ordinances} me={me} />
      <fieldset className="form-section">
        <legend>Photos or documents</legend>
        <Field label="Supporting Photos or Documents (optional)">
          <FileInput multiple kind="complaint_evidence" aria-describedby="pub-evidence-notice" {...form.register('files')} />
        </Field>
        <EvidencePrivacy id="pub-evidence-notice" {...form.register('files_confidential')} />
      </fieldset>
      <ComplainantFields form={form} me={me} />
      {filed && (
        <SentConfirmation key={filed.complaint.complaint_number} heading={<>Complaint <span className="reference">{filed.complaint.complaint_number}</span> filed</>}>
          <p>
            Complaint {filed.complaint.complaint_number} filed at no cost. Confidential complainant details are protected under applicable public-records law.
            {' '}{receiptNote('receipt_held_back' in filed.complaint && filed.complaint.receipt_held_back, filed.email)}
          </p>
          <p>Keep the number: it is how you check on this complaint under Complaint Log Book.</p>
        </SentConfirmation>
      )}
      <div className="form-actions">
        <BusyButton type="submit" className="btn primary" busy={form.busy}>
          {form.busy ? 'Submitting…' : 'Submit Complaint (No Fee)'}
        </BusyButton>
      </div>
    </Form>
  );
}
