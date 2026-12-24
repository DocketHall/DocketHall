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

import { CONTACT_TYPES, FIELD_TYPES, otherDates } from './constants.js';

const options = (types) => types.map(([value, text]) => <option key={value} value={value}>{text}</option>);

export default function FieldBuilder({ vm }) {
  const { fSection, setFSection, fType, setFType, fLabel, setFLabel, fOptionList, setFOptionList, fReq, setFReq, fNotBefore, setFNotBefore, formDraft, editingFieldIdx, resetFieldBuilder, commitDraftField } = vm;
  const dates = otherDates(formDraft.fields, editingFieldIdx);
  return (
    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))', gap: '.45rem', marginTop: '.45rem' }}>
      <label className="labelled-field">
        <span>Section</span>
        <input aria-label="Section name" placeholder="Section (e.g. Application Details)" value={fSection} onChange={(e) => setFSection(e.target.value)} />
      </label>
      <select aria-label="Field format" value={fType} onChange={(e) => setFType(e.target.value)}>
        {options(FIELD_TYPES)}
        <optgroup label="About the person sending the form">{options(CONTACT_TYPES)}</optgroup>
      </select>
      <label className="labelled-field">
        <span>Question / Field Label</span>
        <input aria-label="Question / Field Label"
          placeholder="Question / Field Label"
          value={fLabel}
          onChange={(e) => setFLabel(e.target.value)}
          style={{ gridColumn: '1 / -1' }}
        />
      </label>
      {CONTACT_TYPES.some(([value]) => value === fType) && (
        <p className="field-hint span-all">
          Starts with what the person has already told the city. For somebody else, such as an emergency contact, use Short Text.
        </p>
      )}
      {fType === 'date' && dates.length > 0 && (
        <label className="labelled-field">
          <span>Not before</span>
          <select value={fNotBefore} onChange={(e) => setFNotBefore(e.target.value)}>
            <option value="">Any date</option>
            {dates.map((f) => <option key={f.key} value={f.key}>{f.label}</option>)}
          </select>
        </label>
      )}
      {(fType === 'select' || fType === 'radio') && (
        <div style={{ gridColumn: '1 / -1', display: 'grid', gap: '.4rem' }}>
          <div className="muted" style={{ fontSize: '.82rem', fontWeight: 600 }}>Answer Options</div>
          {fOptionList.map((opt, optIdx) => (
            <div key={optIdx} style={{ display: 'flex', gap: '.4rem', alignItems: 'center' }}>
              <label className="labelled-field">
                <span>Option</span>
                <input
                  type="text"
                  aria-label={`Option ${optIdx + 1}`}
                  placeholder={`Option ${optIdx + 1}`}
                  value={opt}
                  onChange={(e) => {
                    const val = e.target.value;
                    setFOptionList((prev) => prev.map((item, i) => (i === optIdx ? val : item)));
                  }}
                />
              </label>
              {fOptionList.length > 1 && (
                <button
                  type="button"
                  className="btn sm"
                  aria-label={`Remove Option ${optIdx + 1}`}
                  onClick={() => setFOptionList((prev) => prev.filter((_, i) => i !== optIdx))}
                >
                  Remove
                </button>
              )}
            </div>
          ))}
          <div>
            <button
              type="button"
              className="btn sm"
              onClick={() => setFOptionList((prev) => [...prev, ''])}
            >
              + Add Option
            </button>
          </div>
        </div>
      )}
      <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem', fontSize: '.84rem' }}>
        <input type="checkbox" style={{ width: 'auto', flexShrink: 0 }} checked={fReq} onChange={(e) => setFReq(e.target.checked)} />
        Required
      </label>
      <div style={{ textAlign: 'right', display: 'flex', justifyContent: 'flex-end', gap: '.4rem' }}>
        {editingFieldIdx !== null && (
          <button type="button" className="btn sm" onClick={resetFieldBuilder}>Cancel Edit</button>
        )}
        <button type="button" className="btn sm" onClick={commitDraftField}>
          {editingFieldIdx !== null ? 'Update Question' : '+ Add Question'}
        </button>
      </div>
    </div>
  );
}
