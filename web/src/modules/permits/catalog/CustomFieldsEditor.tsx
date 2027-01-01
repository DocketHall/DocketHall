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
import BusyButton from '../../../core/BusyButton.jsx';
import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import Form from '../../../core/Form.jsx';
import { useAppForm } from '../../../core/form.js';
import { validationError } from '../../../core/http.js';
import AnswerTypeOptions from './AnswerTypeOptions.jsx';
import EditQuestionForm from './EditQuestionForm.jsx';
import { VARIANCE_TEMPLATE_FIELDS } from './constants.js';
import type { CustomField, PermitType } from '../detailTypes.js';
import { counted } from '../../../core/words.js';

const BLANK: { section: string; type: CustomField['type']; label: string; required: boolean } = { section: '', type: 'text', label: '', required: false };

const keyFor = (label: string, number: number) => (
  label.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '').slice(0, 40) || `field_${number}`
);

export default function CustomFieldsEditor({ permitType, onSave }: {
  permitType: PermitType; onSave: (next: CustomField[], was: CustomField[]) => Promise<unknown>;
}) {
  const fields = Array.isArray(permitType.custom_fields) ? permitType.custom_fields : [];
  const [editingKey, setEditingKey] = useState<string | null>(null);
  // The next question is often in the same section and answered the same way.
  const [blank, setBlank] = useState(BLANK);
  const form = useAppForm({
    values: blank,
    blankAfter: true,
    send: async ({ section, type, label, required }) => {
      const question = label.trim();
      if (!question) throw validationError([{ loc: ['body', 'label'], msg: 'Enter the question' }]);
      await onSave([
        ...fields,
        { key: keyFor(question, fields.length + 1), section: section.trim() || 'Additional Questions', label: question, type, required, help_text: '' },
      ], fields);
    },
    done: (_, { section, type }) => setBlank({ ...BLANK, section, type }),
  });

  /** Save a new list without the form. A refusal is shown where the form shows its own. */
  const saveList = async (next: CustomField[]) => {
    form.setError(null);
    try {
      await onSave(next, fields);
    } catch (err) {
      form.setError(err);
    }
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
            await saveList(VARIANCE_TEMPLATE_FIELDS);
          }}
        >
          Load Variance Template
        </button>
      </div>
      {fields.length > 0 && (
        <div className="list-grid">
          {fields.map((f, idx) => (
            <div key={f.key} className="panel box-pad-sm">
              {editingKey === f.key ? (
                <EditQuestionForm
                  question={f}
                  onSave={(next, was) => {
                    const put = (question: CustomField) => fields.map((item) => (item.key === f.key ? question : item));
                    return onSave(put(next), put(was));
                  }}
                  onClose={() => setEditingKey(null)}
                />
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
                      onClick={() => setEditingKey(f.key)}
                    >
                      Edit
                    </button>
                    <button
                      type="button"
                      className="btn sm danger"
                      aria-label={`Remove custom question ${f.label || idx + 1}`}
                      onClick={async () => {
                        if (!(await confirmAction({ title: `Remove the question "${f.label}"?`, message: 'This cannot be undone.', confirmLabel: 'Remove', danger: true }))) return;
                        await saveList(fields.filter((item) => item.key !== f.key));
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
      <Form of={form} className="row">
        <label className="labelled-field">
          <span>Section</span>
          <input placeholder="e.g. G. City Code" {...form.register('section')} />
        </label>
        <label className="labelled-field">
          <span>Answer Type</span>
          <select {...form.register('type')}><AnswerTypeOptions /></select>
        </label>
        <label className="labelled-field">
          <span>Question / Field Label</span>
          <input {...form.register('label')} />
        </label>
        <label className="check-label">
          <input type="checkbox" {...form.register('required')} />
          Required
        </label>
        <BusyButton type="submit" className="btn sm primary" busy={form.busy}>
          + Add Question
        </BusyButton>
      </Form>
    </div>
  );
}
