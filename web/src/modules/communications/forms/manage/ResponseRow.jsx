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

import { formatDate } from '../../../../core/api.js';

const NOT_FORWARDED = {
  waiting: 'Waiting to be forwarded by email',
  not_sent: 'Not forwarded by email',
};

export default function ResponseRow({ s, selectedForm, updateSubmission }) {
  return (
    <tr key={s.id}>
      <td className="muted" style={{ fontSize: '.82rem' }}>{formatDate(s.created_at)}</td>
      <td style={{ fontSize: '.85rem' }}>
        <strong>{s.submitter_name || 'Anonymous'}</strong>
        {s.submitter_email && <div className="muted">{s.submitter_email}</div>}
        {NOT_FORWARDED[s.forward_status] && <div><span className="badge">{NOT_FORWARDED[s.forward_status]}</span></div>}
      </td>
      <td style={{ fontSize: '.84rem' }}>
        {Object.entries(s.responses || {}).map(([k, v]) => (
          <div key={k}>
            <strong>{(selectedForm.fields || []).find((f) => f.key === k)?.label || k.replace(/_/g, ' ')}:</strong>{' '}
            {typeof v === 'object' && v !== null ? `${v.answer || ''} — ${v.explanation || ''}` : String(v || '—')}
          </div>
        ))}
      </td>
      <td>
        <select aria-label={`Status of response #${s.id}`}
          aria-describedby="forms-autosave-hint"
          value={s.status}
          style={{ width: 'auto', fontSize: '.82rem', padding: '2px 6px' }}
          onChange={(e) => updateSubmission(s.id, { status: e.target.value })}
        >
          <option value="new">New</option>
          <option value="reviewed">Reviewed</option>
          <option value="archived">Archived</option>
        </select>
        <a
          className="btn sm"
          href={`/api/forms/submissions/${s.id}/pdf`}
          target="_blank"
          rel="noreferrer"
          style={{ marginLeft: '.4rem' }}
        >
          PDF
        <span className="sr-only"> (opens in new tab)</span></a>
        <div style={{ marginTop: '.35rem' }}>
          <label className="labelled-field">
            <span>Staff notes</span>
            <input aria-label={`Staff notes for response #${s.id}`}
              style={{ fontSize: '.78rem', padding: '3px 6px', width: 170 }}
              placeholder="Staff notes…"
              defaultValue={s.staff_notes || ''}
              onBlur={async (e) => {
                const val = e.target.value;
                if (val === (s.staff_notes || '')) return;
                await updateSubmission(s.id, { staff_notes: val });
              }}
            />
          </label>
        </div>
      </td>
    </tr>
  );
}
