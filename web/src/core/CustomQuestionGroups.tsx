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

/* Custom form questions that need several controls: yes/no with a reason, radio choices and the surface table. */

import React from 'react';
import RequiredMark from './RequiredMark.jsx';
import type { ReactNode } from 'react';
import type { CustomQuestion } from './componentTypes.js';

export function computeImperviousChange(existingVal: unknown, proposedVal: unknown) {
  const e = parseFloat(String(existingVal || '').replace(/,/g, ''));
  const p = parseFloat(String(proposedVal || '').replace(/,/g, ''));
  if (!Number.isFinite(e) || !Number.isFinite(p)) return '';
  const diff = p - e;
  return Number.isInteger(diff) ? String(diff) : diff.toFixed(1);
}

/** Several controls under one question. A single control is a `Field`. */
interface QuestionProps {
  field: CustomQuestion;
  value?: unknown;
  helpId?: string;
  needed?: boolean;
  readOnly?: boolean;
  updateField: (key: string, value: unknown) => void;
}

type Row = Record<string, string | undefined>;

function Question({ field, helpId, children }: { field: CustomQuestion; helpId?: string; children: ReactNode }) {
  return (
    <fieldset className="custom-question" aria-describedby={helpId}>
      <legend>
        {field.label}
        {field.required && <RequiredMark spoken />}
      </legend>
      {field.help_text && <p id={helpId} className="field-hint">{field.help_text}</p>}
      {children}
    </fieldset>
  );
}

export function YesNoExplainQuestion({ field: f, value: fval, helpId, needed, readOnly, updateField }: QuestionProps) {
  const key = f.key;
  // The answer as this question saved it.
  const obj = (fval && typeof fval === 'object' ? fval : { answer: '', explanation: '' }) as { answer?: string; explanation?: string };
  const answer = obj.answer || '';
  const explanation = obj.explanation || '';
  return (
    <Question field={f} helpId={helpId}>
      <div className="cluster">
        {['yes', 'no'].map((opt, optIdx) => (
          <label key={opt} className="check">
            <input
              type="radio"
              name={`cf-${key}`}
              value={opt}
              data-field={optIdx === 0 ? key : undefined}
              required={needed}
              disabled={readOnly}
              checked={answer === opt}
              onChange={() => updateField(key, { ...obj, answer: opt })}
            />
            <span>{opt === 'yes' ? 'Yes' : 'No'}</span>
          </label>
        ))}
      </div>
      <textarea
        rows={2}
        readOnly={readOnly}
        aria-label={`${f.label} explanation`}
        aria-describedby={helpId}
        required={needed}
        value={explanation}
        onChange={(e) => updateField(key, { ...obj, explanation: e.target.value })}
        placeholder="Why or why not? Provide details..."
      />
    </Question>
  );
}

export function RadioQuestion({ field: f, value: fval, helpId, needed, readOnly, updateField }: QuestionProps) {
  const key = f.key;
  const opts = Array.isArray(f.options) ? f.options : [];
  return (
    <Question field={f} helpId={helpId}>
      <div className="stack-md">
        {opts.map((opt, optIdx) => (
          <label key={opt} className="check">
            <input
              type="radio"
              name={`cf-${key}`}
              value={opt}
              data-field={optIdx === 0 ? key : undefined}
              required={needed}
              disabled={readOnly}
              checked={fval === opt}
              onChange={() => updateField(key, opt)}
            />
            <span>{opt}</span>
          </label>
        ))}
      </div>
    </Question>
  );
}

export function ImperviousTableQuestion({ field: f, value: fval, helpId, readOnly, updateField }: QuestionProps) {
  const key = f.key;
  const rowLabels = Array.isArray(f.rows) && f.rows.length > 0
    ? f.rows
    : [
        'Home Footprint',
        'Garage',
        'Deck / Porch / Patio',
        'Driveway / Parking',
        'Total Impervious Surface (sq ft)',
      ];
  // The rows as this question saved them.
  const tableVal = (fval && typeof fval === 'object' ? fval : {}) as Record<string, Row | undefined>;
  const updateCell = (rowName: string, col: string, cellVal: string) => {
    const prevRow: Row = tableVal[rowName] && typeof tableVal[rowName] === 'object' ? tableVal[rowName] : {};
    const nextRow: Row = { ...prevRow, [col]: cellVal };
    if (col === 'existing' || col === 'proposed') {
      // A total that can no longer be worked out is cleared; one typed by hand stays.
      const auto = computeImperviousChange(nextRow.existing, nextRow.proposed);
      const wasAuto = computeImperviousChange(prevRow.existing, prevRow.proposed) === String(prevRow.change ?? '');
      if (auto !== '' || wasAuto) nextRow.change = auto;
    }
    updateField(key, { ...tableVal, [rowName]: nextRow });
  };

  return (
    <Question field={f} helpId={helpId}>
      <div role="region" aria-label={f.label || 'Custom field table'} tabIndex={0} className="scroll-x">
        <table aria-label={f.label || 'Custom field table'} aria-describedby={helpId} className="small-text">
          <thead>
            <tr>
              <th scope="col">Surface</th>
              <th scope="col">Existing (sq ft)</th>
              <th scope="col">Proposed (sq ft)</th>
              <th scope="col">Change (sq ft)</th>
            </tr>
          </thead>
          <tbody>
            {rowLabels.map((rname, rowIdx) => {
              const rv: Row = tableVal[rname] && typeof tableVal[rname] === 'object' ? tableVal[rname] : {};
              return (
                <tr key={rname}>
                  <th scope="row">{rname}</th>
                  {['existing', 'proposed', 'change'].map((col) => (
                    <td key={col}>
                      <input
                        type="text"
                        data-field={rowIdx === 0 && col === 'existing' ? key : undefined}
                        readOnly={readOnly}
                        aria-label={`${rname} ${col} (sq ft)`}
                        value={rv[col] || ''}
                        onChange={(e) => updateCell(rname, col, e.target.value)}
                        placeholder="—"
                        className="input-xs"
                      />
                    </td>
                  ))}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </Question>
  );
}
