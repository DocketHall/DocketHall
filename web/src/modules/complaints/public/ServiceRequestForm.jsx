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
import { formatStatusLabel } from '../../../core/StatusBadge.jsx';

function ServiceRequestTracker({ service }) {
  const { woLookupNum, setWoLookupNum, woLookupRes, lookUpRequest } = service;

  return (
    <div style={{ borderTop: '1px solid var(--cd-slate-200)', paddingTop: '.65rem', display: 'flex', gap: '.5rem', alignItems: 'flex-end', flexWrap: 'wrap' }}>
      <div className="field" style={{ margin: 0, flex: '1 1 200px', minWidth: 0, maxWidth: '100%' }}>
        <label htmlFor="pub-311-track">Track 311 Work Order #</label>
        <input id="pub-311-track" placeholder="e.g. WO-2026-0001-1A2B3C4D" value={woLookupNum} onChange={(e) => setWoLookupNum(e.target.value)} />
      </div>
      <button
        type="button"
        className="btn sm"
        onClick={lookUpRequest}
      >
        Check 311 Status
      </button>
      <span role="status" style={{ fontSize: '.88rem' }}>
        {woLookupRes && (woLookupRes.error ? woLookupRes.error : `${woLookupRes.work_order_number}: ${formatStatusLabel(woLookupRes.status)} (${woLookupRes.category}${woLookupRes.assigned_crew ? ` · ${woLookupRes.assigned_crew}` : ''})`)}
      </span>
    </div>
  );
}

export default function ServiceRequestForm({ service }) {
  const { woForm, setWoForm, woDone, woErr, woSubmitting, submitRequest, pinLocation } = service;

  return (
    <form
      className="card"
      style={{ display: 'grid', gap: 10 }}
      onSubmit={submitRequest}
    >
      <h2 style={{ margin: 0, fontSize: '1.1rem' }}>Request a City Service (311)</h2>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 240px), 1fr))', gap: '.6rem' }}>
        <div style={{ padding: '.55rem .75rem', borderRadius: 10, background: 'var(--cd-slate-50)', border: '1px solid var(--cd-slate-300)', fontSize: '.82rem' }}>
          <strong>City Service (311):</strong> Potholes, streetlights, park or trail maintenance, and city infrastructure.
        </div>
        <div style={{ padding: '.55rem .75rem', borderRadius: 10, background: 'var(--cd-slate-50)', border: '1px solid var(--cd-slate-300)', fontSize: '.82rem' }}>
          <strong>Code Complaint:</strong> Zoning, property maintenance, nuisance, noise, or ordinance violations.
        </div>
      </div>
      <FormError
        error={woErr}
        fields={{ description: 'pub-311-desc', reporter_email: 'pub-311-email', reporter_name: 'pub-311-name', location: 'pub-311-location', latitude: 'pub-311-lat', longitude: 'pub-311-lng' }}
      />
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 180px), 1fr))', gap: 10 }}>
        <div className="field" style={{ margin: 0 }}>
          <label htmlFor="pub-311-category">Category</label>
          <select id="pub-311-category" value={woForm.category} onChange={(e) => { const { value } = e.target; setWoForm((f) => ({ ...f, category: value })); }}>
            <option value="Pothole / Street">Pothole / Street</option>
            <option value="Streetlight">Streetlight Outage</option>
            <option value="Water / Sewer">Water / Sewer</option>
            <option value="Snow / Brush">Snow / Brush</option>
            <option value="Parks / Facilities">Parks / Facilities</option>
            <option value="Other">Other</option>
          </select>
        </div>
        <div className="field" style={{ margin: 0 }}>
          <label htmlFor="pub-311-location">Location / Nearest Address</label>
          <input id="pub-311-location" placeholder="e.g. 123 Main St" value={woForm.location} onChange={(e) => { const { value } = e.target; setWoForm((f) => ({ ...f, location: value })); }} />
        </div>
        <div className="field" style={{ margin: 0 }}>
          <label htmlFor="pub-311-name">Your Name (optional)</label>
          <input id="pub-311-name" autoComplete="name" placeholder="Your Name" value={woForm.reporter_name} onChange={(e) => { const { value } = e.target; setWoForm((f) => ({ ...f, reporter_name: value })); }} />
        </div>
        <div className="field" style={{ margin: 0 }}>
          <label htmlFor="pub-311-email">Email (optional)</label>
          <input id="pub-311-email" type="email" autoComplete="email" placeholder="you@example.com" value={woForm.reporter_email} onChange={(e) => { const { value } = e.target; setWoForm((f) => ({ ...f, reporter_email: value })); }} />
        </div>
      </div>
      <div className="field" style={{ margin: 0 }}>
        <label htmlFor="pub-311-desc">Maintenance Issue Description *</label>
        <textarea id="pub-311-desc" required rows={3} placeholder="Describe the maintenance issue..." value={woForm.description} onChange={(e) => { const { value } = e.target; setWoForm((f) => ({ ...f, description: value })); }} />
      </div>
      <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'flex-end' }}>
        <button
          type="button"
          className="btn sm"
          onClick={pinLocation}
        >
          Pin My GPS Location
        </button>
        <div className="field" style={{ margin: 0, maxWidth: 155 }}>
          <label htmlFor="pub-311-lat">Latitude (optional)</label>
          <input id="pub-311-lat" placeholder="e.g. 45.068000" value={woForm.latitude} onChange={(e) => { const { value } = e.target; setWoForm((f) => ({ ...f, latitude: value })); }} />
        </div>
        <div className="field" style={{ margin: 0, maxWidth: 155 }}>
          <label htmlFor="pub-311-lng">Longitude (optional)</label>
          <input id="pub-311-lng" placeholder="e.g. -92.971000" value={woForm.longitude} onChange={(e) => { const { value } = e.target; setWoForm((f) => ({ ...f, longitude: value })); }} />
        </div>
      </div>
      <div className="actions"><BusyButton type="submit" className="btn primary" busy={woSubmitting}>{woSubmitting ? 'Submitting…' : 'Submit 311 Request'}</BusyButton></div>
      {woDone && (
        <div role="status" style={{ padding: '.6rem .8rem', background: 'var(--cd-green-100)', borderRadius: 6, fontSize: '.9rem' }}>
          Submitted Work Order <strong>{woDone.work_order_number}</strong> ({woDone.category}).
        </div>
      )}
      <ServiceRequestTracker service={service} />
    </form>
  );
}
