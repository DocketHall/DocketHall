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

import React, { useState } from 'react';
import DataTable from '../../../core/DataTable.jsx';
import EmptyState from '../../../core/EmptyState.jsx';
import LoadError from '../../../core/LoadError.jsx';
import LoadingSkeleton from '../../../core/LoadingSkeleton.jsx';
import { listOf } from '../../../core/loaded.js';
import { SEARCH_LENGTH } from '../../../core/searchWords.js';
import { usePublicApi } from '../../../core/usePublicApi.js';
import { countFound, useResultAnnouncement } from '../../../public/useResultAnnouncement.js';
import type { PublicFeesOut } from '../../../core/apiTypes/index.js';

/** Everything the city charges, by what it is for. */
export default function FeesPublicTab() {
  const [q, setQ] = useState('');
  const { data, error, loading, reload } = usePublicApi<PublicFeesOut>('/api/fees/public');
  const words = q.trim().toLowerCase().split(/\s+/);
  const groups = listOf(data?.groups)
    .map((g) => ({ ...g, lines: g.lines.filter((l) => words.every((w) => `${g.title} ${l.name} ${l.note}`.toLowerCase().includes(w))) }))
    .filter((g) => g.lines.length > 0);
  useResultAnnouncement(q, data ? countFound(groups.reduce((n, g) => n + g.lines.length, 0), 'fee') : null);

  if (loading) return <div className="card"><LoadingSkeleton variant="table" label="Loading the fee schedule…" /></div>;
  if (!data) return <div className="card"><LoadError what="The fee schedule" message={error} onRetry={reload} /></div>;
  return (
    <div className="stack-lg">
      <div className="card between wraps-head">
        <p className="muted flush">What the city charges now. Your total may include other costs, which you see before you pay.</p>
        <input
          maxLength={SEARCH_LENGTH}
          aria-label="Search fees"
          placeholder="Search fees…"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          className="min-lg"
        />
      </div>
      {groups.length === 0 && (
        <div className="card"><EmptyState>{q.trim() ? 'No fees match your search.' : 'No fees are listed yet.'}</EmptyState></div>
      )}
      {groups.map((g) => (
        <div key={g.title} className="card">
          <h2>{g.title}</h2>
          <div role="region" tabIndex={0} aria-label={g.title} className="scroll-x">
            <DataTable aria-label={g.title}>
              <thead>
                <tr><th scope="col">For</th><th scope="col">Fee</th></tr>
              </thead>
              <tbody>
                {g.lines.map((l, i) => (
                  <tr key={`${l.name} ${i}`}>
                    <td>{l.path ? <a href={l.path}>{l.name}</a> : l.name}</td>
                    <td>
                      <strong>{l.fee}</strong>
                      {l.note && <div className="muted small-text">{l.note}</div>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </DataTable>
          </div>
        </div>
      ))}
    </div>
  );
}
