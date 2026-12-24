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
      <div className="u-display-flex u-dir-column u-gap-25 u-m-p5rem-0-p75rem">
        {formDraft.fields.map((f, idx) => (
          <div key={`${f.key}-${idx}`} className="u-display-flex u-justify-space-between u-items-center u-bg-white u-border-1px-solid-slate-200 u-radius-4px u-p-p25rem-p5rem u-fs-85">
            <div>
              {f.section && <span className="muted">[{f.section}] </span>}
              <strong id={`frm-question-${idx}`}>{f.label}</strong>{' '}
              <span className="muted">({typeLabel(f.type)}{f.required ? ', required' : ''}{labelOf(f.not_before) ? `, not before ${labelOf(f.not_before)}` : ''})</span>
              {Array.isArray(f.options) && f.options.length > 0 && (
                <div className="muted u-fs-80">Options: {f.options.join(' · ')}</div>
              )}
            </div>
            <div className="actions u-gap-25">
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
