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
import { formatDate } from '../../../core/api.js';
import { ComplaintStatusBadge } from '../constants.jsx';

export default function ComplaintDetail({ complaint: selected, headingRef: detailHeadingRef, onClose }) {
  return (
    <div className="u-border-1px-solid-gray-200 u-radius-8px u-p-12px u-display-grid u-gap-8px">
      <div className="u-display-flex u-justify-space-between u-items-center">
        <h2 ref={detailHeadingRef} tabIndex={-1} className="u-m-0 u-fs-110">{selected.complaint_number}</h2>
        <button type="button" className="btn sm" onClick={onClose}>Close</button>
      </div>
      <div><ComplaintStatusBadge status={selected.status} /></div>
      <div><strong>Property:</strong> {selected.subject_property_address || '—'}</div>
      <div><strong>Ordinance:</strong> {selected.ordinance_section || '—'}</div>
      <div><strong>Conduct:</strong> {selected.conduct_description}</div>
      {selected.investigation_report && (
        <div className="u-bg-slate-50 u-p-8px u-radius-6px">
          <strong>Investigation Report:</strong> {selected.investigation_report}
        </div>
      )}
      {selected.final_resolution && (
        <div className="u-bg-green-50 u-p-8px u-radius-6px">
          <strong>Final Resolution:</strong> {selected.final_resolution}
        </div>
      )}
      {(selected.messages || []).length > 0 && (
        <div>
          <strong>Updates:</strong>
          <div className="u-display-grid u-gap-6px u-mt-4px">
            {selected.messages.map((m) => (
              <div key={m.id} className="u-bg-slate-50 u-p-8px u-radius-6px u-fs-p8125rem">
                <div className="u-display-flex u-justify-space-between u-mb-2px">
                  <strong>{m.sender_username || 'City Staff'}</strong>
                  <span className="muted u-fs-p6875rem">{formatDate(m.created_at)}</span>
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
          <ul className="u-m-4px-0-0 u-pl-18px">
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
