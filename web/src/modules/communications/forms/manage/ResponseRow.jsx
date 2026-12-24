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
      <td className="muted u-fs-80">{formatDate(s.created_at)}</td>
      <td className="u-fs-85">
        <strong>{s.submitter_name || 'Anonymous'}</strong>
        {s.submitter_email && <div className="muted">{s.submitter_email}</div>}
        {NOT_FORWARDED[s.forward_status] && <div><span className="badge">{NOT_FORWARDED[s.forward_status]}</span></div>}
      </td>
      <td className="u-fs-85">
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
          className="u-w-auto u-fs-80 u-p-2px-p5rem"
          onChange={(e) => updateSubmission(s.id, { status: e.target.value })}
        >
          <option value="new">New</option>
          <option value="reviewed">Reviewed</option>
          <option value="archived">Archived</option>
        </select>
        <a
          className="btn sm u-ml-50"
          href={`/api/forms/submissions/${s.id}/pdf`}
          target="_blank"
          rel="noreferrer"
        >
          PDF
        <span className="sr-only"> (opens in new tab)</span></a>
        <div className="u-mt-25">
          <label className="labelled-field">
            <span>Staff notes</span>
            <input aria-label={`Staff notes for response #${s.id}`}
              className="u-fs-80 u-p-p25rem-p5rem u-w-170px"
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
