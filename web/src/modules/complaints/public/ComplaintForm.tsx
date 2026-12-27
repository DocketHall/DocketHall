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
import OrdinancePresets from '../OrdinancePresets.jsx';
import type { useOrdinancePresets } from '../useOrdinancePresets.js';
import AddressPicker from '../../../core/AddressPicker.jsx';
import { todayIso } from '../../../core/api.js';
import BusyButton from '../../../core/BusyButton.jsx';
import Field from '../../../core/Field.jsx';
import FormError from '../../../core/FormError.jsx';
import { EvidencePrivacy } from '../EvidenceUpload.jsx';
import SentConfirmation from '../../../core/SentConfirmation.jsx';
import type { Resident } from '../types.js';
import type { useComplaintFiling } from './useComplaintFiling.js';
import FileInput from '../../../core/FileInput.jsx';
import { EMAIL_LENGTH, PHONE_LENGTH } from '../../../core/contactLimits.js';

type Filing = ReturnType<typeof useComplaintFiling>;

/** Sends the reader to sign in or register, then back to `path`. */
export type RequireAuth = (path: string, register: boolean, message: string) => void;

function IncidentFields({ filing, ordinances, me }: { filing: Filing; ordinances: ReturnType<typeof useOrdinancePresets>; me?: Resident | null }) {
  const {
    conduct, setConduct, subjectProperty, setSubjectProperty, subjectPerson, setSubjectPerson,
    ordinance, setOrdinance, dateObserved, setDateObserved,
  } = filing;

  return (
    <fieldset className="form-section">
      <legend>What happened</legend>
      <Field label="Specific Conduct Complained About" required hint="Say what you saw, where, and any contact you have already had about it. These words are published exactly as typed in the public Complaint Log Book once staff start work on the complaint or close it, so leave out your name and anything that identifies you.">
        <textarea id="pub-complaint-conduct" name="conduct_description" rows={6} maxLength={5000} value={conduct} onChange={(e) => setConduct(e.target.value)} />
      </Field>
      <AddressPicker
        me={me}
        prefill={false}
        label="Property / Location Involved"
        hint="A street address or the nearest corner."
        name="subject_property_address"
        value={subjectProperty}
        onChange={setSubjectProperty}
      />
      <div className="field-row">
        <Field label="Date Observed" hint="Today or earlier.">
          <input id="pub-complaint-date" className="input" name="date_observed" type="date" max={todayIso()} value={dateObserved} onChange={(e) => setDateObserved(e.target.value)} />
        </Field>
      </div>
      <div className="field-row">
        <Field label="People Involved (if known)">
          <input className="input" name="subject_person_name" maxLength={200} value={subjectPerson} onChange={(e) => setSubjectPerson(e.target.value)} />
        </Field>
        <Field label="Ordinance Provision (if known)">
          <input className="input" name="ordinance_section" list="pub-ord-presets" maxLength={200} value={ordinance} onChange={(e) => setOrdinance(e.target.value)} />
        </Field>
      </div>
      <OrdinancePresets id="pub-ord-presets" ordinances={ordinances} />
      <LocationFields filing={filing} />
    </fieldset>
  );
}

function LocationFields({ filing }: { filing: Filing }) {
  const { compLat, setCompLat, compLng, setCompLng, pinComplaintLocation } = filing;

  return (
    <details open={Boolean(compLat || compLng) || undefined}>
      <summary className="disclosure text-link">Add a map location (optional)</summary>
      <div className="stack gap-above">
        <p className="field-hint">Use this when there is no street address, such as a spot in a park. Your device will ask before it shares where you are.</p>
        <div className="form-actions">
          <button type="button" className="btn" onClick={pinComplaintLocation}>Pin My GPS Location</button>
        </div>
        <div className="field-row short">
          <Field label="Latitude (optional)" hint="For example 45.068000">
            <input id="pub-complaint-lat" name="latitude" inputMode="decimal" value={compLat} onChange={(e) => setCompLat(e.target.value)} />
          </Field>
          <Field label="Longitude (optional)" hint="For example -92.971000">
            <input id="pub-complaint-lng" name="longitude" inputMode="decimal" value={compLng} onChange={(e) => setCompLng(e.target.value)} />
          </Field>
        </div>
      </div>
    </details>
  );
}

function ComplainantFields({ filing, me }: { filing: Filing; me?: Resident | null }) {
  const {
    isAnonymous, setIsAnonymous, isRealProperty, setIsRealProperty, complainantName, setComplainantName,
    complainantEmail, setComplainantEmail, complainantPhone, setComplainantPhone, complainantAddress, setComplainantAddress,
  } = filing;
  const noReply = isAnonymous || (!complainantEmail.trim() && !complainantPhone.trim());

  return (
    <fieldset className="form-section">
      <legend>About you</legend>
      <p className="field-hint">Confidential: your details are never shown in the public log.</p>
      <label className="check">
        <input type="checkbox" checked={isAnonymous} onChange={(e) => setIsAnonymous(e.target.checked)} />
        <span>File anonymously (accepted at staff discretion)</span>
      </label>
      <label className="check">
        <input type="checkbox" checked={isRealProperty} onChange={(e) => setIsRealProperty(e.target.checked)} />
        <span>Complaint involves the use of real property (confidential complainant protection)</span>
      </label>
      {!isAnonymous && (
        <>
          <div className="field-row">
            <Field label="Your Name (Private)">
              <input className="input" name="complainant_name" autoComplete="name" maxLength={200} value={complainantName} onChange={(e) => setComplainantName(e.target.value)} />
            </Field>
            <Field label="Email (Private)">
              <input id="pub-complaint-email" className="input" name="complainant_email" type="email" autoComplete="email" maxLength={EMAIL_LENGTH} value={complainantEmail} onChange={(e) => setComplainantEmail(e.target.value)} />
            </Field>
          </div>
          <div className="field-row">
            <Field label="Phone (Private)">
              <input className="input" name="complainant_phone" type="tel" autoComplete="tel" maxLength={PHONE_LENGTH} value={complainantPhone} onChange={(e) => setComplainantPhone(e.target.value)} />
            </Field>
          </div>
          <AddressPicker
            me={me}
            use="mailing"
            question="Your address (private)"
            label="Your Address (Private)"
            name="complainant_address"
            value={complainantAddress}
            onChange={setComplainantAddress}
          />
        </>
      )}
      {noReply && <p className="field-hint">You can send this with no contact details, but then we cannot reply to you or ask you a question.</p>}
    </fieldset>
  );
}

/** `heading` is left out on a page that already has this title. */
export default function ComplaintForm({ me, onRequireAuth, filing, ordinances, heading = 'File a Code Complaint' }: {
  me?: Resident | null;
  onRequireAuth?: RequireAuth;
  filing: Filing;
  ordinances: ReturnType<typeof useOrdinancePresets>;
  heading?: string;
}) {
  const {
    setFiles, filesConfidential, setFilesConfidential, fileInputKey, submitting, formMsg, handleFileComplaint,
  } = filing;

  return (
    <form className="card form-stack" onSubmit={handleFileComplaint}>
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
      <IncidentFields filing={filing} ordinances={ordinances} me={me} />
      <fieldset className="form-section">
        <legend>Photos or documents</legend>
        <Field label="Supporting Photos or Documents (optional)">
          <FileInput key={fileInputKey} multiple kind="complaint_evidence" aria-describedby="pub-evidence-notice" onChange={(e) => setFiles(Array.from(e.target.files || []))} />
        </Field>
        <EvidencePrivacy id="pub-evidence-notice" confidential={filesConfidential} onChange={setFilesConfidential} />
      </fieldset>
      <ComplainantFields filing={filing} me={me} />
      <FormError
        error={formMsg.isError ? (formMsg.error || formMsg.text) : null}
        fields={{ conduct_description: 'pub-complaint-conduct', complainant_email: 'pub-complaint-email', date_observed: 'pub-complaint-date', latitude: 'pub-complaint-lat', longitude: 'pub-complaint-lng' }}
      />
      {formMsg.text && !formMsg.isError && (
        formMsg.number ? (
          <SentConfirmation key={formMsg.number} heading={<>Complaint <span className="reference">{formMsg.number}</span> filed</>}>
            <p>{formMsg.text}</p>
            <p>Keep the number: it is how you check on this complaint under Complaint Log Book.</p>
          </SentConfirmation>
        ) : <div className="form-success"><p>{formMsg.text}</p></div>
      )}
      <div className="form-actions">
        <BusyButton type="submit" className="btn primary" busy={submitting}>
          {submitting ? 'Submitting…' : 'Submit Complaint (No Fee)'}
        </BusyButton>
      </div>
    </form>
  );
}
