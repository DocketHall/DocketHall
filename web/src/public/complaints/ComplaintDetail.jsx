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

export default function ComplaintDetail({ complaint: selected, headingRef: detailHeadingRef, onClose }) {
  return (
    <div style={{ border: '1px solid var(--cd-gray-200)', borderRadius: 8, padding: 12, display: 'grid', gap: 8 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <h2 ref={detailHeadingRef} tabIndex={-1} style={{ margin: 0, fontSize: '1.1rem' }}>{selected.complaint_number}</h2>
        <button type="button" className="btn sm" onClick={onClose}>Close</button>
      </div>
      <div><ComplaintStatusBadge status={selected.status} /></div>
      <div><strong>Property:</strong> {selected.subject_property_address || '—'}</div>
      <div><strong>Ordinance:</strong> {selected.ordinance_section || '—'}</div>
      <div><strong>Conduct:</strong> {selected.conduct_description}</div>
      {selected.investigation_report && (
        <div style={{ background: 'var(--cd-slate-50)', padding: 8, borderRadius: 6 }}>
          <strong>Investigation Report:</strong> {selected.investigation_report}
        </div>
      )}
      {selected.final_resolution && (
        <div style={{ background: 'var(--cd-green-50)', padding: 8, borderRadius: 6 }}>
          <strong>Final Resolution:</strong> {selected.final_resolution}
        </div>
      )}
      {(selected.messages || []).length > 0 && (
        <div>
          <strong>Updates:</strong>
          <div style={{ display: 'grid', gap: 6, marginTop: 4 }}>
            {selected.messages.map((m) => (
              <div key={m.id} style={{ background: 'var(--cd-slate-50)', padding: 8, borderRadius: 6, fontSize: '.8125rem' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 2 }}>
                  <strong>{m.sender_username || 'City Staff'}</strong>
                  <span className="muted" style={{ fontSize: '.6875rem' }}>{formatDate(m.created_at)}</span>
                </div>
                <div>{m.body}</div>
              </div>
            ))}
          </div>
        </div>
      )}
      {(selected.documents || []).length > 0 && (
        <div>
          <strong>Public Documents:</strong>
          <ul style={{ margin: '4px 0 0', paddingLeft: 18 }}>
            {selected.documents.map((d) => (
              <li key={d.id}>
                <a href={`/api/complaints/documents/${d.id}/download?complaint_number=${encodeURIComponent(selected.complaint_number)}`} target="_blank" rel="noreferrer">{d.filename}<span className="sr-only"> (opens in new tab)</span></a>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
