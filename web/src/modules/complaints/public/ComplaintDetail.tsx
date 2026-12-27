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
import type { Ref } from 'react';
import type { Complaint } from '../types.js';
import { formatDate } from '../../../core/api.js';
import { isPdf } from '../../../core/isPdf.js';
import RequestAccessibleVersionButton from '../../../core/RequestAccessibleVersionButton.jsx';
import StatusBadge from '../../../core/StatusBadge.jsx';

interface ComplaintDetailProps {
  complaint: Complaint;
  headingRef?: Ref<HTMLHeadingElement>;
  onClose: () => void;
}

export default function ComplaintDetail({ complaint: selected, headingRef: detailHeadingRef, onClose }: ComplaintDetailProps) {
  return (
    <div className="panel box-pad stack-md">
      <div className="between">
        <h2 ref={detailHeadingRef} tabIndex={-1} className="card-title">{selected.complaint_number}</h2>
        <button type="button" className="btn sm" onClick={onClose}>Close</button>
      </div>
      <div><StatusBadge kind="complaint_status" status={selected.status} /></div>
      <div><strong>Property:</strong> {selected.subject_property_address || '—'}</div>
      <div><strong>Ordinance:</strong> {selected.ordinance_section || '—'}</div>
      <div><strong>Conduct:</strong> {selected.conduct_description}</div>
      {selected.investigation_report && (
        <div className="surface box-pad">
          <strong>Investigation Report:</strong> {selected.investigation_report}
        </div>
      )}
      {selected.final_resolution && (
        <div className="box-success box-pad">
          <strong>Final Resolution:</strong> {selected.final_resolution}
        </div>
      )}
      {selected.messages && selected.messages.length > 0 && (
        <div>
          <strong>Updates:</strong>
          <div className="list-grid gap-above-sm">
            {selected.messages.map((m) => (
              <div key={m.id} className="surface box-pad small-text">
                <div className="head-row">
                  <strong>{m.sender_username || 'City Staff'}</strong>
                  <span className="muted small-text">{formatDate(m.created_at)}</span>
                </div>
                <div>{m.body}</div>
              </div>
            ))}
          </div>
        </div>
      )}
      {selected.documents && selected.documents.length > 0 && (
        <div>
          <strong>Public Documents:</strong>
          <ul className="sublist">
            {selected.documents.map((d) => (
              <li key={d.id}>
                <a href={`/api/complaints/documents/${d.id}/download?complaint_number=${encodeURIComponent(selected.complaint_number)}`} target="_blank" rel="noreferrer">{d.filename}<span className="sr-only"> (opens in new tab)</span></a>
                {isPdf(d) && (
                  <>{' '}<RequestAccessibleVersionButton documentTitle={`${d.filename} (complaint ${selected.complaint_number})`} documentUrl={`/api/complaints/documents/${d.id}/download?complaint_number=${encodeURIComponent(selected.complaint_number)}`} /></>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
