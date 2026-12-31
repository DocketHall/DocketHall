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
import type { CustomField, PermitType } from '../detailTypes.js';
import { counted } from '../../../core/words.js';

const CONTACT_OPTIONS = (
  <optgroup label="About the person applying">
    <option value="name">Applicant&apos;s Name</option>
    <option value="email">Applicant&apos;s Email</option>
    <option value="phone">Applicant&apos;s Phone</option>
    <option value="address">Applicant&apos;s Address</option>
  </optgroup>
);

export default function CustomFieldsEditor({ permitType, onSave }: {
  permitType: PermitType; onSave: (next: CustomField[], was: CustomField[]) => Promise<unknown>;
}) {
  const fields = Array.isArray(permitType.custom_fields) ? permitType.custom_fields : [];
  const [section, setSection] = useState('');
  const [label, setLabel] = useState('');
  const [ftype, setFtype] = useState<CustomField['type']>('text');
  const [req, setReq] = useState(false);
  const [editIdx, setEditIdx] = useState<number | null>(null);
  const [editDraft, setEditDraft] = useState<CustomField | null>(null);
  // The question as it was when somebody began to edit it: the list may be loaded again before they save.
  const [editWas, setEditWas] = useState<CustomField | null>(null);

  const [saveError, setSaveError] = useState<unknown>(null);
  /** Whether the new list of questions was saved. A refusal is shown with the questions. */
  const save = async (next: CustomField[], was = fields) => {
    setSaveError(null);
    try {
      await onSave(next, was);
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
    <div className="divided stack-md">
      <div className="between">
        <strong>Custom Form Questions ({fields.length})</strong>
        <button
          type="button"
          className="btn sm"
          onClick={async () => {
            if (fields.length && !(await confirmAction({ title: `Replace the ${counted(fields.length, 'question')} on this form with the variance template?`, message: 'The questions on it now are deleted.', confirmLabel: 'Replace Questions', danger: true }))) return;
            await save(VARIANCE_TEMPLATE_FIELDS);
          }}
        >
          Load Variance Template
        </button>
      </div>
      {fields.length > 0 && (
        <div className="list-grid">
          {fields.map((f, idx) => (
            <div key={`${f.key}-${idx}`} className="panel box-pad-sm">
              {editIdx === idx && editDraft ? (
                <div className="row">
                  <label className="labelled-field">
                    <span>Section</span>
                    <input
                      value={editDraft.section || ''}
                      onChange={(e) => { const { value } = e.target; setEditDraft(d => ({ ...d!, section: value })); }}
                    />
                  </label>
                  <label className="labelled-field">
                    <span>Answer Type</span>
                  <select
                    value={editDraft.type || 'text'}
                    onChange={(e) => { const { value } = e.target; setEditDraft(d => ({ ...d!, type: value as CustomField['type'] })); }}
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
                      onChange={(e) => { const { value } = e.target; setEditDraft(d => ({ ...d!, label: value })); }}
                    />
                  </label>
                  <label className="check-label">
                    <input
                      type="checkbox"
                      checked={Boolean(editDraft.required)}
                      onChange={(e) => { const { checked } = e.target; setEditDraft(d => ({ ...d!, required: checked })); }}
                    />
                    Required
                  </label>
                  <div className="item-actions">
                    <button
                      type="button"
                      className="btn sm primary"
                      onClick={async () => {
                        const next = fields.map((item, i) => (i === idx ? { ...item, ...editDraft } : item));
                        if (!(await save(next, fields.map((item, i) => (i === idx ? editWas! : item))))) return;
                        setEditIdx(null);
                        setEditDraft(null);
                      }}
                    >
                      Save
                    </button>
                    <button
                      type="button"
                      className="btn sm"
                      onClick={() => { setEditIdx(null); setEditDraft(null); }}
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              ) : (
                <div className="between">
                  <div>
                    {f.section && <span className="muted">[{f.section}] </span>}
                    <strong>{f.label}</strong>{' '}
                    <span className="muted">({f.type}{f.required ? ', required' : ''})</span>
                  </div>
                  <div className="item-actions">
                    <button
                      type="button"
                      className="btn sm"
                      aria-label={`Edit custom field ${f.label}`}
                      onClick={() => { setEditIdx(idx); setEditWas(f); setEditDraft({ ...f }); }}
                    >
                      Edit
                    </button>
                    <button
                      type="button"
                      className="btn sm danger"
                      aria-label={`Remove custom question ${f.label || idx + 1}`}
                      onClick={async () => {
                        if (!(await confirmAction({ title: `Remove the question "${f.label}"?`, message: 'This cannot be undone.', confirmLabel: 'Remove', danger: true }))) return;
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
      <div className="row">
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
        <select value={ftype} onChange={(e) => setFtype(e.target.value as CustomField['type'])}>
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
            onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); void addField(); } }}
          />
        </label>
        <label className="check-label">
          <input type="checkbox" checked={req} onChange={(e) => setReq(e.target.checked)} />
          Required
        </label>
        <button type="button" className="btn sm primary" onClick={addField}>
          + Add Question
        </button>
      </div>
    </div>
  );
}
