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

import { formatDateOnly, todayIso } from '../../../core/api.js';
import type { QueuedInspection } from './storage.js';

export default function QueueCard({ ins, hasDraft, waiting, openInspection }: {
  ins: QueuedInspection; hasDraft?: boolean; waiting?: boolean; openInspection: (ins: QueuedInspection) => void;
}) {
  const overdue = ins.result === 'scheduled' && Boolean(ins.scheduled_date) && ins.scheduled_date! < todayIso();
  return (
    <div
      key={ins.id}
      onClick={() => openInspection(ins)}
      style={{
        padding: '.85rem',
        border: '1px solid var(--cd-slate-500)',
        borderRadius: 8,
        cursor: 'pointer',
        background: hasDraft || waiting ? 'var(--cd-amber-50)' : 'var(--cd-white)',
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center',
        gap: '.75rem',
        flexWrap: 'wrap',
      }}
    >
      <div>
        <div className="card-subject">
          {ins.inspection_type} — {ins.property_address || ins.permit_number}
        </div>
        <div className="muted small-text gap-above-sm">
          Permit {ins.permit_number} · {formatDateOnly(ins.scheduled_date, 'Unscheduled')}
          {ins.requested_window ? ` (${ins.requested_window})` : ''}
          {ins.inspector ? ` · Inspector: ${ins.inspector}` : ' · No inspector assigned'}
        </div>
      </div>
      <div className="actions">
        {overdue && <span className="badge disabled">Overdue</span>}
        {hasDraft && <span className="badge draft">Offline Draft</span>}
        {waiting && <span className="badge draft">Waiting to Sync</span>}
        <span className={`badge ${ins.result === 'passed' ? 'final' : ins.result === 'failed' ? 'disabled' : ''}`}>
          {ins.result === 'scheduled' && ins.awaiting_confirmation ? 'requested' : ins.result}
        </span>
        <button
          type="button"
          className="btn sm primary"
          data-focus-key={`inspect-${ins.id}`}
          aria-label={`Inspect ${ins.inspection_type} for ${ins.property_address || ins.permit_number}`}
          onClick={(e) => { e.stopPropagation(); openInspection(ins); }}
        >
          Inspect
        </button>
      </div>
    </div>
  );
}
