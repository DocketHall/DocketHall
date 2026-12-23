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
import { formatDate } from '../../core/api.js';
import { ComplaintStatusBadge } from '../../modules/complaints/constants.jsx';

export default function ComplaintCard({ c, isSel, onOpen }) {
  return (
    <article
      style={{
        border: isSel ? '2px solid var(--cd-primary)' : '1px solid var(--cd-border)',
        borderRadius: 12,
        padding: '.95rem 1.05rem',
        background: isSel ? 'var(--cd-blue-50)' : 'var(--cd-white)',
        display: 'flex',
        flexDirection: 'column',
        justifyContent: 'space-between',
        gap: '.5rem',
        minWidth: 0,
      }}
    >
      <div>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '.4rem', marginBottom: '.35rem' }}>
          <button
            type="button"
            data-focus-key={`complaint-${c.id}`}
            className="link-btn"
            style={{ fontWeight: 700, fontSize: '.95rem', padding: 0 }}
            aria-pressed={isSel}
            onClick={() => onOpen(c)}
          >
            {c.complaint_number}
          </button>
          <ComplaintStatusBadge status={c.status} />
        </div>
        <div style={{ fontWeight: 600, fontSize: '.94rem', marginBottom: '.25rem', overflowWrap: 'anywhere' }}>
          {c.subject_property_address || c.subject_person_name || '—'}
        </div>
        <div className="muted" style={{ fontSize: '.82rem', display: 'flex', flexWrap: 'wrap', gap: '.4rem' }}>
          <span>Received {formatDate(c.created_at)}</span>
          {c.ordinance_section && <span>· {c.ordinance_section}</span>}
        </div>
      </div>
      <div style={{ fontSize: '.85rem', paddingTop: '.45rem', borderTop: '1px solid var(--cd-slate-100)', overflowWrap: 'anywhere' }}>
        {c.final_resolution
          ? `${c.final_resolution.slice(0, 90)}${c.final_resolution.length > 90 ? '…' : ''}`
          : <span className="muted">Pending resolution</span>}
      </div>
    </article>
  );
}
