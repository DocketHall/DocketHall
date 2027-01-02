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
import Tag from '../../../core/Tag.jsx';
import DataTable from '../../../core/DataTable.jsx';
import EmptyState from '../../../core/EmptyState.jsx';
import LoadError from '../../../core/LoadError.jsx';
import { formatDateOnly } from '../../../core/api.js';
import type { OrdinanceRecord } from '../types.js';

interface OrdinanceHistoryProps {
  ordinancesErr: string;
  ordinances: OrdinanceRecord[];
  loadOrdinances: () => void;
}

export default function OrdinanceHistory({ ordinancesErr, ordinances, loadOrdinances }: OrdinanceHistoryProps) {
  return (
    <div className="card">
      <h3 className="flush-top">Ordinance &amp; Resolution Passage History</h3>
      {ordinancesErr ? (
        <LoadError message={ordinancesErr} onRetry={loadOrdinances} />
      ) : !ordinances.length ? (
        <EmptyState>No ordinances or resolutions recorded yet.</EmptyState>
      ) : (
        <div role="region" tabIndex={0} aria-label="Ordinance & Resolution Passage History" className="scroll-x">
        <DataTable aria-label="Ordinance & Resolution Passage History">
          <thead>
            <tr><th scope="col">Ord / Res #</th><th scope="col">Title</th><th scope="col">Meeting</th><th scope="col">Motion / Second</th><th scope="col">Vote</th><th scope="col">Action</th></tr>
          </thead>
          <tbody>
            {ordinances.map((o) => (
              <tr key={o.item_id}>
                <td><strong>{o.ordinance_number || '—'}</strong></td>
                <td>{o.title}</td>
                <td>{formatDateOnly(o.meeting_date, '—')} · {o.body}</td>
                <td>{[o.minutes_motion_by, o.minutes_second_by].filter(Boolean).join(' / ') || '—'}</td>
                <td>{o.minutes_vote || '—'}</td>
                <td>
                  <Tag>{o.minutes_action || 'Pending'}</Tag>
                  {(o.motions ?? []).map((m) => (
                    <div key={m.id} className="small-text">{[m.motion, m.minutes_action, m.minutes_vote].filter(Boolean).join(' · ')}</div>
                  ))}
                </td>
              </tr>
            ))}
          </tbody>
        </DataTable>
        </div>
      )}
    </div>
  );
}
