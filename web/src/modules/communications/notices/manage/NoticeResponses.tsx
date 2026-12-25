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

import DataTable from '../../../../core/DataTable.jsx';
import EmptyState from '../../../../core/EmptyState.jsx';
import { formatDate } from '../../../../core/api.js';
import { downloadCsv } from '../../../../core/csv.js';
import type { Ref } from 'react';
import type { Notice, NoticeResponse } from '../../types.js';

/** The responses to one post, while they are open. */
export interface ResponsePanel {
  notice: Notice;
  items: NoticeResponse[];
}

interface NoticeResponsesProps {
  respPanel: ResponsePanel;
  setRespPanel: (panel: ResponsePanel | null) => void;
  responsesHeadingRef: Ref<HTMLHeadingElement>;
}

export default function NoticeResponses({ respPanel, setRespPanel, responsesHeadingRef }: NoticeResponsesProps) {
  return (
    <div className="card">
      <div className="between wraps-head">
        <h2 ref={responsesHeadingRef} tabIndex={-1} className="flush">
          {respPanel.notice.category === 'job' ? 'Job Applications' : 'Registered Bid Plan-Holders'} — {respPanel.notice.title} ({respPanel.items.length})
        </h2>
        <div className="actions">
          {respPanel.items.length > 0 && (
            <button
              type="button"
              className="btn sm"
              onClick={() => downloadCsv(`notice-${respPanel.notice.id}-responses.csv`, [
                ['Name', 'Email', 'Phone', 'Organization', 'Note', 'Submitted'],
                ...respPanel.items.map((r) => [r.applicant_name, r.applicant_email, r.applicant_phone, r.organization, r.cover_note, r.created_at]),
              ])}
            >
              Export CSV
            </button>
          )}
          <button type="button" className="btn sm" aria-label="Close responses" onClick={() => setRespPanel(null)}>Close</button>
        </div>
      </div>
      {!respPanel.items.length ? (
        <EmptyState>No responses submitted yet.</EmptyState>
      ) : (
        <div role="region" tabIndex={0} aria-label={respPanel.notice.category === 'job' ? 'Job Applications' : 'Registered Bid Plan-Holders'} className="scroll-x">
        <DataTable aria-label={respPanel.notice.category === 'job' ? 'Job Applications' : 'Registered Bid Plan-Holders'}>
          <thead>
            <tr><th scope="col">Name</th><th scope="col">Contact</th><th scope="col">Organization</th><th scope="col">Note</th><th scope="col">Submitted</th></tr>
          </thead>
          <tbody>
            {respPanel.items.map((r) => (
              <tr key={r.id}>
                <td><strong>{r.applicant_name}</strong></td>
                <td>{[r.applicant_email, r.applicant_phone].filter(Boolean).join(' · ') || '—'}</td>
                <td>{r.organization || '—'}</td>
                <td>{r.cover_note || '—'}</td>
                <td className="muted">{formatDate(r.created_at)}</td>
              </tr>
            ))}
          </tbody>
        </DataTable>
        </div>
      )}
    </div>
  );
}
