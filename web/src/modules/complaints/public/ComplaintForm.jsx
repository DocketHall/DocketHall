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
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import { EVIDENCE_TYPES, EvidencePrivacy } from '../EvidenceUpload.jsx';

function ComplainantFields({ filing }) {
  const {
    isAnonymous, setIsAnonymous, isRealProperty, setIsRealProperty, complainantName, setComplainantName,
    complainantEmail, setComplainantEmail, complainantPhone, setComplainantPhone, complainantAddress, setComplainantAddress,
  } = filing;

  return (
    <fieldset style={{ background: 'var(--cd-blue-50)', border: '1px solid var(--cd-blue-200)', borderRadius: 8, padding: 12, margin: 0, display: 'grid', gap: 8 }}>
      <legend style={{ fontWeight: 700, padding: '0 .25rem' }}>Complainant Privacy &amp; Contact (Confidential — Never in Public Log)</legend>
      <label style={{ display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer' }}>
        <input type="checkbox" style={{ width: 'auto', flexShrink: 0 }} checked={isAnonymous} onChange={(e) => setIsAnonymous(e.target.checked)} />
        <span>File anonymously (accepted at staff discretion)</span>
      </label>
      <label style={{ display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer' }}>
        <input type="checkbox" style={{ width: 'auto', flexShrink: 0 }} checked={isRealProperty} onChange={(e) => setIsRealProperty(e.target.checked)} />
        <span>Complaint involves the use of real property (confidential complainant protection)</span>
      </label>
      {!isAnonymous && (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 200px), 1fr))', gap: 10 }}>
          <label>
            <div className="muted" style={{ fontSize: '.75rem' }}>Your Name (Private)</div>
            <input className="input" autoComplete="name" value={complainantName} onChange={(e) => setComplainantName(e.target.value)} />
          </label>
          <label>
            <div className="muted" style={{ fontSize: '.75rem' }}>Email (Private)</div>
            <input id="pub-complaint-email" className="input" type="email" autoComplete="email" value={complainantEmail} onChange={(e) => setComplainantEmail(e.target.value)} />
          </label>
          <label>
            <div className="muted" style={{ fontSize: '.75rem' }}>Phone (Private)</div>
            <input className="input" type="tel" autoComplete="tel" value={complainantPhone} onChange={(e) => setComplainantPhone(e.target.value)} />
          </label>
          <label>
            <div className="muted" style={{ fontSize: '.75rem' }}>Your Address (Private)</div>
            <input className="input" autoComplete="street-address" value={complainantAddress} onChange={(e) => setComplainantAddress(e.target.value)} />
          </label>
        </div>
      )}
    </fieldset>
  );
}

function IncidentFields({ filing, presets }) {
  const { subjectProperty, setSubjectProperty, subjectPerson, setSubjectPerson, ordinance, setOrdinance, dateObserved, setDateObserved } = filing;

  return (
    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 200px), 1fr))', gap: 10 }}>
      <label>
        <div className="muted" style={{ fontSize: '.75rem' }}>Property / Location Involved</div>
        <input className="input" value={subjectProperty} onChange={(e) => setSubjectProperty(e.target.value)} placeholder="e.g. 123 Main St" />
      </label>
      <label>
        <div className="muted" style={{ fontSize: '.75rem' }}>Person(s) Involved (if known)</div>
        <input className="input" value={subjectPerson} onChange={(e) => setSubjectPerson(e.target.value)} />
      </label>
      <label>
        <div className="muted" style={{ fontSize: '.75rem' }}>Ordinance Provision (if known)</div>
        <input className="input" list="pub-ord-presets" value={ordinance} onChange={(e) => setOrdinance(e.target.value)} />
        <datalist id="pub-ord-presets">
          {presets.map((o) => <option key={o} value={o} />)}
        </datalist>
      </label>
      <label>
        <div className="muted" style={{ fontSize: '.75rem' }}>Date Observed</div>
        <input className="input" type="date" value={dateObserved} onChange={(e) => setDateObserved(e.target.value)} />
      </label>
    </div>
  );
}

function LocationFields({ filing }) {
  const { compLat, setCompLat, compLng, setCompLng, pinComplaintLocation } = filing;

  return (
    <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
      <button
        type="button"
        className="btn sm"
        onClick={pinComplaintLocation}
      >
        Pin My GPS Location
      </button>
      <label>
        <div className="muted" style={{ fontSize: '.75rem' }}>Latitude (optional)</div>
        <input id="pub-complaint-lat" value={compLat} onChange={(e) => setCompLat(e.target.value)} style={{ width: 'min(100%, 175px)' }} />
      </label>
      <label>
        <div className="muted" style={{ fontSize: '.75rem' }}>Longitude (optional)</div>
        <input id="pub-complaint-lng" value={compLng} onChange={(e) => setCompLng(e.target.value)} style={{ width: 'min(100%, 175px)' }} />
      </label>
    </div>
  );
}

export default function ComplaintForm({ me, onRequireAuth, filing, presets }) {
  const {
    conduct, setConduct, setFiles, filesConfidential, setFilesConfidential, fileInputKey, submitting, formMsg, handleFileComplaint,
  } = filing;

  return (
    <form className="card" onSubmit={handleFileComplaint} style={{ display: 'grid', gap: 12 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
        <h2 style={{ margin: 0, fontSize: '1.1rem' }}>File a Code Complaint</h2>
        {!me && (
          <span className="muted" style={{ fontSize: '.8125rem' }}>
            Want to follow this later in My Reports?{' '}
            <button type="button" className="link-btn" onClick={() => onRequireAuth('/app#my-complaints', false, 'Sign in or create an account to track your reports.')}>
              Sign in / Register
            </button>
          </span>
        )}
      </div>
      <ComplainantFields filing={filing} />
      <IncidentFields filing={filing} presets={presets} />
      <LocationFields filing={filing} />
      <label style={{ display: 'block', width: '100%' }}>
        <div className="muted" style={{ fontSize: '.75rem', marginBottom: 4 }}>Specific Conduct Complained About *</div>
        <textarea
          id="pub-complaint-conduct"
          rows={8}
          required
          style={{ width: '100%', minHeight: 180, boxSizing: 'border-box', resize: 'vertical' }}
          value={conduct}
          onChange={(e) => setConduct(e.target.value)}
          placeholder="Describe the conduct, location, and any prior personal contact attempts..."
        />
      </label>
      <label>
        <div className="muted" style={{ fontSize: '.75rem' }}>Supporting Photos or Documents (optional)</div>
        <input key={fileInputKey} type="file" multiple accept={EVIDENCE_TYPES} aria-describedby="pub-evidence-notice" onChange={(e) => setFiles(Array.from(e.target.files || []))} />
      </label>
      <EvidencePrivacy id="pub-evidence-notice" confidential={filesConfidential} onChange={setFilesConfidential} />
      <FormError
        error={formMsg.isError ? (formMsg.error || formMsg.text) : null}
        fields={{ conduct_description: 'pub-complaint-conduct', complainant_email: 'pub-complaint-email', latitude: 'pub-complaint-lat', longitude: 'pub-complaint-lng' }}
      />
      {formMsg.text && !formMsg.isError && <div className="ok-msg" role="status">{formMsg.text}</div>}
      <div>
        <BusyButton type="submit" className="btn primary" busy={submitting}>
          {submitting ? 'Submitting…' : 'Submit Complaint (No Fee)'}
        </BusyButton>
      </div>
    </form>
  );
}
