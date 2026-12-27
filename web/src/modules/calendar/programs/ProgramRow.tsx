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
import PageLinks from '../../../core/PageLinks.jsx';
import RowActions from '../../../core/RowActions.jsx';
import StatusBadge from '../../../core/StatusBadge.jsx';
import { formatDateOnly } from '../../../core/api.js';
import { programSlug, reservePath } from '../../../core/reservePaths.js';
import { shownFee } from '../../../core/money.js';
import type { Program } from '../types.js';

export default function ProgramRow({ program: p, openRoster, startEdit, deleteProgram }: {
  program: Program;
  openRoster: (program: Program) => void;
  startEdit: (program: Program) => void;
  deleteProgram: (program: Program) => void;
}) {
  return (
    <tr>
      <td>
        <strong>{p.title}</strong>
        <div className="muted small-text">
          {p.category}{p.age_group ? ` · ${p.age_group}` : ''}{p.location ? ` · ${p.location}` : ''}
        </div>
      </td>
      <td className="small-text">
        <div>{formatDateOnly(p.start_date)}{p.end_date ? ` → ${formatDateOnly(p.end_date)}` : ''}</div>
        {p.schedule_summary && <div className="muted small-text">{p.schedule_summary}</div>}
      </td>
      <td className="small-text nowrap">
        <strong>{p.enrolled_count}</strong> / {p.capacity > 0 ? p.capacity : '∞'}
        {p.waitlist_count > 0 && <div className="muted small-text">Waitlist: {p.waitlist_count}</div>}
      </td>
      <td className="small-text nowrap">{shownFee(p.fee_amount)}</td>
      <td><StatusBadge kind="program_status" status={p.status} /></td>
      <td className="nowrap">
        <RowActions label={`More actions for program ${p.title || p.name}`} focusGroup="program-delete">
          <button type="button" className="btn sm primary" aria-label={`Roster (${p.enrolled_count + p.waitlist_count}): ${p.title}`} data-focus-key={`roster-${p.id}`} onClick={() => openRoster(p)}>
            Roster ({p.enrolled_count + p.waitlist_count})
          </button>
          <PageLinks path={reservePath(programSlug(p))} name={p.title} />
          <button type="button" className="btn sm" aria-label={`Edit program ${p.title || p.name}`} data-focus-key={`program-edit-${p.id}`} onClick={() => startEdit(p)}>Edit</button>
          <button type="button" className="btn sm danger" aria-label={`Delete program ${p.title || p.name}`} data-focus-group="program-delete" onClick={() => deleteProgram(p)}>Delete</button>
        </RowActions>
      </td>
    </tr>
  );
}
