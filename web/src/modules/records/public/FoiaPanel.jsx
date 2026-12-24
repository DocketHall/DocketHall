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
import FormError from '../../../core/FormError.jsx';
import { formatStatusLabel } from '../../../core/StatusBadge.jsx';

function FoiaRequestForm({ foia }) {
  const { foiaForm, setFoiaForm, foiaErr, foiaSubmitting, submitFoia } = foia;

  return (
    <form
      className="row"
      style={{ gap: '.6rem', alignItems: 'flex-end', marginBottom: '.75rem' }}
      onSubmit={submitFoia}
    >
      <div style={{ flex: '1 1 100%' }}>
        <FormError
          error={foiaErr}
          fields={{ requester_name: 'foia-req-name', requester_email: 'foia-req-email', subject: 'foia-req-subject', description: 'foia-req-details' }}
        />
      </div>
      <div className="field" style={{ flex: '1 1 160px', minWidth: 0 }}>
        <label htmlFor="foia-req-name">Your Name *</label>
        <input id="foia-req-name" required autoComplete="name" placeholder="Your Name" value={foiaForm.requester_name} onChange={(e) => { const { value } = e.target; setFoiaForm((f) => ({ ...f, requester_name: value })); }} />
      </div>
      <div className="field" style={{ flex: '1 1 170px', minWidth: 0 }}>
        <label htmlFor="foia-req-email">Email</label>
        <input id="foia-req-email" type="email" autoComplete="email" placeholder="you@example.com" value={foiaForm.requester_email} onChange={(e) => { const { value } = e.target; setFoiaForm((f) => ({ ...f, requester_email: value })); }} />
      </div>
      <div className="field" style={{ flex: '2 1 200px', minWidth: 0 }}>
        <label htmlFor="foia-req-subject">Records Subject *</label>
        <input id="foia-req-subject" required placeholder="Records Subject" value={foiaForm.subject} onChange={(e) => { const { value } = e.target; setFoiaForm((f) => ({ ...f, subject: value })); }} />
      </div>
      <div className="field" style={{ flex: '2 1 200px', minWidth: 0 }}>
        <label htmlFor="foia-req-details">Details / Date Range</label>
        <input id="foia-req-details" placeholder="Details / Date Range" value={foiaForm.description} onChange={(e) => { const { value } = e.target; setFoiaForm((f) => ({ ...f, description: value })); }} />
      </div>
      <BusyButton type="submit" className="btn sm primary" busy={foiaSubmitting}>{foiaSubmitting ? 'Submitting…' : 'Submit Request'}</BusyButton>
    </form>
  );
}

function FoiaStatusLookup({ foia }) {
  const { foiaLookupNum, setFoiaLookupNum, foiaLookupRes, lookUpFoia } = foia;

  return (
    <div style={{ display: 'flex', gap: '.5rem', alignItems: 'center', flexWrap: 'wrap' }}>
      <label className="labelled-field">
        <span>Track public records request number</span>
        <input aria-label="Track public records request number" placeholder="Track Request # (e.g. PRR-2026-0001-1A2B3C4D5E6F)" value={foiaLookupNum} onChange={(e) => setFoiaLookupNum(e.target.value)} style={{ width: 'min(100%, 290px)' }} />
      </label>
      <button
        type="button"
        className="btn sm"
        onClick={lookUpFoia}
      >
        Check Status
      </button>
      <span role="status" style={{ fontSize: '.88rem' }}>
        {foiaLookupRes && (
          <>
          {foiaLookupRes.error ? foiaLookupRes.error : (
            <>
              {foiaLookupRes.request_number}: {formatStatusLabel(foiaLookupRes.status)} (Due {formatDateOnly(foiaLookupRes.due_date, '—')})
              {foiaLookupRes.fulfillment_filename && (foiaLookupRes.status === 'ready' || foiaLookupRes.status === 'fulfilled') && (
                <> · <a href={`/api/records/requests/public-download/${encodeURIComponent(foiaLookupRes.request_number)}`} target="_blank" rel="noreferrer">Download {foiaLookupRes.fulfillment_filename}<span className="sr-only"> (opens in new tab)</span></a></>
              )}
            </>
          )}
          </>
        )}
      </span>
    </div>
  );
}

export default function FoiaPanel({ foia }) {
  return (
    <div style={{ marginBottom: '1rem', padding: '1rem', border: '1px solid var(--cd-border-interactive)', borderRadius: 12, background: 'var(--cd-slate-50)' }}>
      <h2 style={{ marginTop: 0, fontSize: '1.08rem' }}>Submit or Track a Public Records (FOIA / Data Practices) Request</h2>
      <p className="muted" style={{ margin: '0 0 .65rem', fontSize: '.82rem' }}>Fields marked with * are required.</p>
      <FoiaRequestForm foia={foia} />
      {foia.foiaResult && (
        <div role="status" style={{ padding: '.5rem .75rem', background: 'var(--cd-green-100)', borderRadius: 6, marginBottom: '.65rem', fontSize: '.9rem' }}>
          Submitted <strong>{foia.foiaResult.request_number}</strong> — Target Response Date: <strong>{formatDateOnly(foia.foiaResult.due_date)}</strong>
        </div>
      )}
      <FoiaStatusLookup foia={foia} />
    </div>
  );
}
