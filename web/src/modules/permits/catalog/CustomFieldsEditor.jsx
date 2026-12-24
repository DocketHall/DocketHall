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

import { useState } from 'react';
import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import FormError from '../../../core/FormError.jsx';
import { validationError } from '../../../core/http.js';
import { VARIANCE_TEMPLATE_FIELDS } from './constants.js';

const CONTACT_OPTIONS = (
  <optgroup label="About the person applying">
    <option value="name">Applicant&apos;s Name</option>
    <option value="email">Applicant&apos;s Email</option>
    <option value="phone">Applicant&apos;s Phone</option>
    <option value="address">Applicant&apos;s Address</option>
  </optgroup>
);

export default function CustomFieldsEditor({ permitType, onSave }) {
  const fields = Array.isArray(permitType.custom_fields) ? permitType.custom_fields : [];
  const [section, setSection] = useState('');
  const [label, setLabel] = useState('');
  const [ftype, setFtype] = useState('text');
  const [req, setReq] = useState(false);
  const [editIdx, setEditIdx] = useState(null);
  const [editDraft, setEditDraft] = useState(null);

  const [saveError, setSaveError] = useState(null);
  /** Whether the new list of questions was saved. A refusal is shown with the questions. */
  const save = async (next) => {
    setSaveError(null);
    try {
      await onSave(next);
      return true;
    } catch (err) {
      setSaveError(err);
      return false;
    }
  };

  const addField = async () => {
    if (!label.trim()) {
      setSaveError(validationError([{ loc: ['body', 'label'], msg: 'Enter the question' }]));
      return;
    }
    const next = [
      ...fields,
      {
        key: label.trim().toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '').slice(0, 40) || `field_${fields.length + 1}`,
        section: section.trim() || 'Additional Questions',
        label: label.trim(),
        type: ftype,
        required: req,
        help_text: '',
      },
    ];
    if (!(await save(next))) return;
    setLabel('');
    setReq(false);
  };

  return (
    <div className="subpanel question-builder">
      <div className="between builder-heading">
        <strong>Custom Form Questions ({fields.length})</strong>
        <button
          type="button"
          className="btn sm compact"
          onClick={async () => {
            if (fields.length && !(await confirmAction({ message: `Replace the ${fields.length} question(s) on this form with the variance template?`, confirmLabel: 'Replace Questions', danger: true }))) return;
            await save(VARIANCE_TEMPLATE_FIELDS);
          }}
        >
          Load Variance Template
        </button>
      </div>
      {fields.length > 0 && (
        <div className="builder-list">
          {fields.map((f, idx) => (
            <div key={`${f.key}-${idx}`} className="builder-item">
              {editIdx === idx && editDraft ? (
                <div className="builder-form">
                  <label className="labelled-field">
                    <span>Section</span>
                    <input
                      value={editDraft.section || ''}
                      onChange={(e) => { const { value } = e.target; setEditDraft(d => ({ ...d, section: value })); }}
                    />
                  </label>
                  <label className="labelled-field">
                    <span>Answer Type</span>
                  <select
                    value={editDraft.type || 'text'}
                    onChange={(e) => { const { value } = e.target; setEditDraft(d => ({ ...d, type: value })); }}
                  >
                    <option value="text">Short Text</option>
                    <option value="textarea">Long Text</option>
                    <option value="yes_no_explain">Yes / No + Explain</option>
                    <option value="impervious_table">Impervious Surface Table</option>
                    <option value="number">Number</option>
                    <option value="date">Date</option>
                    {CONTACT_OPTIONS}
                  </select>
                  </label>
                  <label className="labelled-field">
                    <span>Question / Field Label</span>
                    <input
                      value={editDraft.label || ''}
                      onChange={(e) => { const { value } = e.target; setEditDraft(d => ({ ...d, label: value })); }}
                      className="span-all"
                    />
                  </label>
                  <label className="check-label">
                    <input
                      type="checkbox"
                      checked={Boolean(editDraft.required)}
                      onChange={(e) => { const { checked } = e.target; setEditDraft(d => ({ ...d, required: checked })); }}
                    />
                    Required
                  </label>
                  <div className="item-actions">
                    <button
                      type="button"
                      className="btn sm primary compact"
                      onClick={async () => {
                        const next = fields.map((item, i) => (i === idx ? { ...item, ...editDraft } : item));
                        if (!(await save(next))) return;
                        setEditIdx(null);
                        setEditDraft(null);
                      }}
                    >
                      Save
                    </button>
                    <button
                      type="button"
                      className="btn sm compact"
                      onClick={() => { setEditIdx(null); setEditDraft(null); }}
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              ) : (
                <div className="builder-line">
                  <div>
                    {f.section && <span className="muted">[{f.section}] </span>}
                    <strong>{f.label}</strong>{' '}
                    <span className="muted">({f.type}{f.required ? ', required' : ''})</span>
                  </div>
                  <div className="item-actions">
                    <button
                      type="button"
                      className="btn sm compact"
                      aria-label={`Edit custom field ${f.label}`}
                      onClick={() => { setEditIdx(idx); setEditDraft({ ...f }); }}
                    >
                      Edit
                    </button>
                    <button
                      type="button"
                      className="btn sm danger compact"
                      aria-label={`Remove custom question ${f.label || idx + 1}`}
                      onClick={async () => {
                        if (!(await confirmAction({ message: `Remove the question "${f.label}"?`, confirmLabel: 'Remove', danger: true }))) return;
                        await save(fields.filter((_, i) => i !== idx));
                      }}
                    >
                      &times;
                    </button>
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
      <FormError error={saveError} />
      <div className="builder-form">
        <label className="labelled-field">
          <span>Section</span>
          <input
            placeholder="e.g. G. City Code"
            value={section}
            onChange={(e) => setSection(e.target.value)}
          />
        </label>
        <label className="labelled-field">
          <span>Answer Type</span>
        <select value={ftype} onChange={(e) => setFtype(e.target.value)}>
          <option value="text">Short Text</option>
          <option value="textarea">Long Text</option>
          <option value="yes_no_explain">Yes / No + Explain</option>
          <option value="impervious_table">Impervious Surface Table</option>
          <option value="number">Number</option>
          <option value="date">Date</option>
          {CONTACT_OPTIONS}
        </select>
        </label>
        <label className="labelled-field">
          <span>Question / Field Label</span>
          <input
            name="label"
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); addField(); } }}
            className="span-all"
          />
        </label>
        <label className="check-label">
          <input type="checkbox" checked={req} onChange={(e) => setReq(e.target.checked)} />
          Required
        </label>
        <button type="button" className="btn sm primary compact" onClick={addField}>
          + Add Question
        </button>
      </div>
    </div>
  );
}
