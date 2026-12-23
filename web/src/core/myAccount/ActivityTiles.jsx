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

/** The count tiles, each opening the list it counts. */
export default function ActivityTiles({ counts, enabled, inspections, showRentals, showFoia, onNavigate, setTab }) {
  return (
    <div
      style={{
        display: 'grid',
        gridTemplateColumns: 'repeat(auto-fit, minmax(128px, 1fr))',
        gap: '.75rem',
        marginBottom: '1rem',
      }}
    >
    {enabled.has('permits') && (
      <button type="button" className="card" style={{ marginBottom: 0, cursor: 'pointer', textAlign: 'left', width: '100%' }} onClick={() => onNavigate('my-permits')}>
        <div className="muted" style={{ fontSize: '.8rem' }}>Open Permits</div>
        <div style={{ fontSize: '1.6rem', fontWeight: 700 }}>{counts.open_permits ?? 0}</div>
        <div className="muted" style={{ fontSize: '.78rem' }}>{counts.total_permits ?? 0} total</div>
      </button>
    )}
    {enabled.has('permits') && (
      <button type="button" className="card" style={{ marginBottom: 0, cursor: 'pointer', textAlign: 'left', width: '100%' }} onClick={() => onNavigate('my-permits')}>
        <div className="muted" style={{ fontSize: '.8rem' }}>Upcoming Inspections</div>
        <div style={{ fontSize: '1.6rem', fontWeight: 700 }}>{counts.upcoming_inspections ?? 0}</div>
        <div className="muted" style={{ fontSize: '.78rem' }}>{inspections.length} total</div>
      </button>
    )}
    {enabled.has('complaints') && (
      <button type="button" className="card" style={{ marginBottom: 0, cursor: 'pointer', textAlign: 'left', width: '100%' }} onClick={() => onNavigate('my-complaints')}>
        <div className="muted" style={{ fontSize: '.8rem' }}>Open 311 Requests</div>
        <div style={{ fontSize: '1.6rem', fontWeight: 700 }}>{counts.open_complaints ?? 0}</div>
        <div className="muted" style={{ fontSize: '.78rem' }}>{counts.total_complaints ?? 0} total</div>
      </button>
    )}
    {showRentals && (
      <button type="button" className="card" style={{ marginBottom: 0, cursor: 'pointer', textAlign: 'left', width: '100%' }} onClick={() => setTab('reservations')}>
        <div className="muted" style={{ fontSize: '.8rem' }}>Facility Bookings</div>
        <div style={{ fontSize: '1.6rem', fontWeight: 700 }}>{counts.reservations ?? 0}</div>
        <div className="muted" style={{ fontSize: '.78rem' }}>By account email</div>
      </button>
    )}
    {showFoia && (
      <button type="button" className="card" style={{ marginBottom: 0, cursor: 'pointer', textAlign: 'left', width: '100%' }} onClick={() => setTab('records')}>
        <div className="muted" style={{ fontSize: '.8rem' }}>FOIA Requests</div>
        <div style={{ fontSize: '1.6rem', fontWeight: 700 }}>{counts.records_requests ?? 0}</div>
        <div className="muted" style={{ fontSize: '.78rem' }}>By account email</div>
      </button>
    )}
    <button type="button" className="card" style={{ marginBottom: 0, cursor: 'pointer', textAlign: 'left', width: '100%' }} onClick={() => setTab('bills')}>
      <div className="muted" style={{ fontSize: '.8rem' }}>Bills &amp; Citations</div>
      <div style={{ fontSize: '1.6rem', fontWeight: 700 }}>{counts.bills ?? 0}</div>
      <div className="muted" style={{ fontSize: '.78rem' }}>By account email</div>
    </button>
    <button type="button" className="card" style={{ marginBottom: 0, cursor: 'pointer', textAlign: 'left', width: '100%' }} onClick={() => setTab('forms')}>
      <div className="muted" style={{ fontSize: '.8rem' }}>Forms &amp; Alerts</div>
      <div style={{ fontSize: '1.6rem', fontWeight: 700 }}>
        {(counts.form_submissions ?? 0) + (counts.subscriptions ?? 0)}
      </div>
      <div className="muted" style={{ fontSize: '.78rem' }}>
        {counts.form_submissions ?? 0} forms &middot; {counts.subscriptions ?? 0} alerts
      </div>
    </button>
    </div>
  );
}
