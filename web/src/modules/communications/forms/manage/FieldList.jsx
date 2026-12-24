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

import { typeLabel } from './constants.js';

export default function FieldList({ formDraft, startEditField, removeField }) {
  const labelOf = (key) => formDraft.fields.find((f) => f.key === key)?.label;
  return (
    <>
    {(formDraft.fields || []).length > 0 && (
      <div style={{ display: 'flex', flexDirection: 'column', gap: '.3rem', margin: '.5rem 0 .7rem' }}>
        {formDraft.fields.map((f, idx) => (
          <div key={`${f.key}-${idx}`} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', background: 'var(--cd-white)', border: '1px solid var(--cd-slate-200)', borderRadius: 4, padding: '4px 8px', fontSize: '.84rem' }}>
            <div>
              {f.section && <span className="muted">[{f.section}] </span>}
              <strong id={`frm-question-${idx}`}>{f.label}</strong>{' '}
              <span className="muted">({typeLabel(f.type)}{f.required ? ', required' : ''}{labelOf(f.not_before) ? `, not before ${labelOf(f.not_before)}` : ''})</span>
              {Array.isArray(f.options) && f.options.length > 0 && (
                <div className="muted" style={{ fontSize: '.78rem' }}>Options: {f.options.join(' · ')}</div>
              )}
            </div>
            <div className="actions" style={{ gap: '.35rem' }}>
              <button aria-label={`Edit field: ${f.label}`} type="button" className="btn sm" aria-describedby={`frm-question-${idx}`} onClick={() => startEditField(f, idx)}>
                Edit
              </button>
              <button
                type="button"
                className="btn sm danger"
                aria-label={`Remove question ${f.label || idx + 1}`}
                onClick={() => removeField(idx)}
              >
                &times;
              </button>
            </div>
          </div>
        ))}
      </div>
    )}
    </>
  );
}
