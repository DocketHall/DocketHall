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
import { formatDateOnly } from '../../../core/api.js';
import type { Program } from '../types.js';

export default function ProgramCard({ program: p, single, formOpen, onRegister }: {
  program: Program; single: boolean; formOpen: boolean; onRegister: (program: Program) => void;
}) {
  const spotsText = p.capacity > 0
    ? (p.is_full ? 'Full (Waitlist open)' : `${p.spots_remaining} of ${p.capacity} spots left`)
    : 'Open enrollment';
  return (
    <div
      className="card stack flush"
    >
      <div>
        <div className="head-row">
          <strong>{single ? 'Details' : p.title}</strong>
          <Tag>{p.category}</Tag>
        </div>
        <div className="muted help-text">
          {formatDateOnly(p.start_date)}{p.end_date ? ` – ${formatDateOnly(p.end_date)}` : ''}
          {p.schedule_summary ? ` · ${p.schedule_summary}` : ''}
        </div>
        {(p.location || p.age_group || p.instructor) && (
          <div className="muted help-text">
            {[p.age_group, p.location, p.instructor ? `Instructor: ${p.instructor}` : ''].filter(Boolean).join(' · ')}
          </div>
        )}
        {!single && p.description && <p className="subtitle">{p.description}</p>}
      </div>
      <div className="between card-actions">
        <div className="small-text">
          <strong>{p.fee_text}</strong>{p.fee_how && <span className="muted"> ({p.fee_how})</span>} · <span className="muted">{spotsText}</span>
          {p.fee_note && <div className="muted">{p.fee_note}</div>}
        </div>
        {p.status === 'open' ? (!(single && formOpen) && (
          <button
            type="button"
            className="btn sm primary"
            onClick={() => onRegister(p)}
          >
            {p.is_full ? 'Join Waitlist' : 'Register'}
            {' '}<span className="sr-only">for {p.title}</span>
          </button>
        )) : (
          <Tag>Closed</Tag>
        )}
      </div>
    </div>
  );
}
