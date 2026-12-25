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
import type { ChecklistDocument } from '../detailTypes.js';

/** The documents an item asks for besides insurance, plans and a survey. */
export default function ExtraDocumentsEditor({ documents, onChange }: {
  documents: ChecklistDocument[]; onChange: (documents: ChecklistDocument[]) => void;
}) {
  const change = (idx: number, values: Partial<ChecklistDocument>) => onChange(documents.map((d, i) => (i === idx ? { ...d, ...values } : d)));
  return (
    <fieldset>
      <legend>Other documents</legend>
      {documents.map((d, idx) => (
        <div key={idx} className="form-stack">
          <input aria-label={`Document ${idx + 1} name`} placeholder="Document name" maxLength={120} value={d.name} onChange={(e) => change(idx, { name: e.target.value })} />
          <input aria-label={`Document ${idx + 1} note`} placeholder="Note for applicants (optional)" maxLength={500} value={d.note} onChange={(e) => change(idx, { note: e.target.value })} />
          <label className="check-label">
            <input type="checkbox" checked={d.required} onChange={(e) => change(idx, { required: e.target.checked })} />
            Required
          </label>
          <button type="button" className="btn sm" aria-label={`Remove document ${idx + 1}`} onClick={() => onChange(documents.filter((_, i) => i !== idx))}>Remove</button>
        </div>
      ))}
      <button type="button" className="btn sm" onClick={() => onChange([...documents, { name: '', note: '', required: true }])}>Add Document</button>
    </fieldset>
  );
}
