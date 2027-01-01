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
import DataTable from '../../../core/DataTable.jsx';
import { formatDate, formatDateOnly } from '../../../core/api.js';
import LoadError from '../../../core/LoadError.jsx';
import { listOf } from '../../../core/loaded.js';
import { useApi } from '../../../core/useApi.js';
import type { SectionRevisionOut } from '../../../core/apiTypes/index.js';

export default function RevisionHistory({ sectionId }: { sectionId: number }) {
  const loaded = useApi<SectionRevisionOut[]>(`/api/codification/sections/${sectionId}/revisions`, { fallback: 'The revision history could not be loaded.' });
  const revisions = listOf(loaded.data);
  return (
    <div className="card">
      <h2>City Code Revision History</h2>
      {loaded.error ? (
        <LoadError message={loaded.error} onRetry={loaded.reload} />
      ) : !revisions.length ? (
        <p className="muted">No revisions recorded yet.</p>
      ) : (
        <div role="region" tabIndex={0} aria-label="City Code Revision History" className="scroll-x">
        <DataTable aria-label="City Code Revision History">
          <thead>
            <tr><th scope="col">Date</th><th scope="col">Ordinance</th><th scope="col">Effective</th><th scope="col">Summary</th><th scope="col">Edited By</th></tr>
          </thead>
          <tbody>
            {revisions.map(r => (
              <tr key={r.id}>
                <td className="muted">{formatDate(r.created_at)}</td>
                <td>{r.ordinance_number || '—'}</td>
                <td>{formatDateOnly(r.effective_date, '—')}</td>
                <td>
                  <div>{r.change_summary}</div>
                  {(r.previous_body || r.new_body) && (
                    <details className="help-text">
                      <summary className="text-link clickable">View Snapshot</summary>
                      <div className="surface box-pad-sm keep-lines scroll-y gap-above-sm">
                        {r.new_body || r.previous_body}
                      </div>
                    </details>
                  )}
                </td>
                <td>{r.edited_by || '—'}</td>
              </tr>
            ))}
          </tbody>
        </DataTable>
        </div>
      )}
    </div>
  );
}
