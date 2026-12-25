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
import type { FormDraft, FormField } from '../../types.js';

interface FieldListProps {
  formDraft: FormDraft;
  startEditField: (field: FormField, index: number) => void;
  removeField: (index: number) => void;
}

export default function FieldList({ formDraft, startEditField, removeField }: FieldListProps) {
  const labelOf = (key?: string) => formDraft.fields.find((f) => f.key === key)?.label;
  return (
    <>
    {(formDraft.fields || []).length > 0 && (
      <div className="stack-sm gap-between">
        {formDraft.fields.map((f, idx) => (
          <div key={`${f.key}-${idx}`} className="panel box-pad between">
            <div>
              {f.section && <span className="muted">[{f.section}] </span>}
              <strong id={`frm-question-${idx}`}>{f.label}</strong>{' '}
              <span className="muted">({typeLabel(f.type)}{f.required ? ', required' : ''}{labelOf(f.not_before) ? `, not before ${labelOf(f.not_before)}` : ''})</span>
              {Array.isArray(f.options) && f.options.length > 0 && (
                <div className="muted small-text">Options: {f.options.join(' · ')}</div>
              )}
            </div>
            <div className="actions gap-sm">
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
