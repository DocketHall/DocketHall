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

import BusyButton from '../../../../core/BusyButton.jsx';
import Field from '../../../../core/Field.jsx';
import Form from '../../../../core/Form.jsx';
import { useState, type Ref } from 'react';
import { useWatch } from 'react-hook-form';
import { announce } from '../../../../core/announce.js';
import { api, missingError } from '../../../../core/api.js';
import { NOT_SENT, useAppForm } from '../../../../core/form.js';
import { changedFields } from '../../../../core/formFields.js';
import { refresh } from '../../../../core/loaded.js';
import { useToast } from '../../../../core/toast.jsx';
import type { StaffFormOut } from '../../../../core/apiTypes/index.js';
import { EMPTY_FORM, draftPayload, formToDraft } from './constants.js';
import { EMPTY_QUESTION, hasOptions, questionToDraft, withQuestion, type QuestionDraft } from './question.js';
import FieldList from './FieldList.jsx';
import FieldBuilder from './FieldBuilder.jsx';
import type { CityForm } from '../../types.js';

interface FormEditorProps {
  /** Null for a new form. */
  saved: CityForm | null;
  headingRef: Ref<HTMLHeadingElement>;
  onClose: (options?: { saved?: boolean }) => void;
}

/** Give it another `key` for another form. */
export default function FormEditor({ saved, headingRef, onClose }: FormEditorProps) {
  const showToast = useToast();
  // The question being written. `visit` changes when another one is started.
  const [writing, setWriting] = useState<{ visit: number; index: number | null; start: QuestionDraft }>({ visit: 0, index: null, start: EMPTY_QUESTION });
  const write = (index: number | null, start = EMPTY_QUESTION) => setWriting((now) => ({ visit: now.visit + 1, index, start }));

  const form = useAppForm({
    values: saved ? formToDraft(saved) : EMPTY_FORM,
    record: saved?.id ?? null,
    send: (values) => {
      // What is still in the question's boxes belongs to the form too.
      const draft = question.getValues();
      if (!draft.label.trim() && hasOptions(draft.type) && draft.options.some((option) => option.trim())) {
        throw new Error('Please enter a Question / Field Label for your options before saving.');
      }
      const payload = draftPayload(draft.label.trim() ? { ...values, fields: withQuestion(values.fields, draft, writing.index) } : values);
      if (!saved) return api<StaffFormOut>('/api/forms', { method: 'POST', body: JSON.stringify(payload) });
      const changes = changedFields(payload, draftPayload(formToDraft(saved)));
      return api<StaffFormOut>(`/api/forms/${saved.id}`, { method: 'PATCH', body: JSON.stringify(changes), opened: saved });
    },
    done: async () => {
      showToast(saved ? 'Form updated' : 'Form created', 'ok');
      onClose({ saved: true });
      await refresh('/api/forms');
    },
  });
  const question = useAppForm({
    values: writing.start,
    record: writing.visit,
    send: async (draft) => {
      form.setError(draft.label.trim() ? null : missingError('label'));
      if (!draft.label.trim()) return NOT_SENT;
      form.set('fields', withQuestion(form.getValues('fields'), draft, writing.index));
      // The next question is often of the same kind.
      write(null, { ...EMPTY_QUESTION, section: draft.section, type: draft.type });
    },
  });
  const [fields, kind] = useWatch({ control: form.control, name: ['fields', 'form_kind'] });

  const removeField = (index: number) => {
    if (writing.index === index) write(null);
    // The question being edited moves up when an earlier one is removed.
    else if (writing.index !== null && index < writing.index) setWriting((now) => ({ ...now, index: writing.index! - 1 }));
    form.set('fields', fields.filter((_, i) => i !== index));
    announce('Question removed');
  };

  return (
    <div className="card">
      <h2 ref={headingRef} tabIndex={-1}>{saved ? 'Edit Form / Poll' : 'Create New Form or Opinion Poll'}</h2>
      <Form of={form} fields={{ label: 'frm-question' }}>
        <div className="row gap-below">
          <Field label="Title" className="field-main" required>
            <input id="frm-title" {...form.register('title')} />
          </Field>
          <div className="field field-sm">
            <label htmlFor="frm-kind">Type</label>
            <select id="frm-kind" {...form.register('form_kind')}>
              <option value="form">Custom Form / Application</option>
              <option value="poll">Community Opinion Poll</option>
            </select>
          </div>
          <div className="field field-sm">
            <label htmlFor="frm-closes">Closes After Date</label>
            <input id="frm-closes" type="date" {...form.register('closes_at')} />
          </div>
        </div>

        <div className="field gap-below">
          <label htmlFor="frm-desc">Description / Instructions</label>
          <input id="frm-desc" {...form.register('description')} />
        </div>

        <div className="field gap-below">
          <label htmlFor="frm-forward">Forward Submissions To (optional, comma-separated email addresses)</label>
          <input
            id="frm-forward"
            placeholder="e.g. planner@city.gov, engineer@city.gov"
            {...form.register('forward_emails')}
          />
        </div>

        <div className="cluster-section">
          <label className="check-option">
            <input type="checkbox" className="keep-size" {...form.register('is_public')} />
            <span>Published on Public Portal</span>
          </label>
          <label className="check-option">
            <input type="checkbox" className="keep-size" {...form.register('allow_anonymous')} />
            <span>{kind === 'poll' ? 'Informal poll: anyone can vote without signing in, and may vote more than once' : 'Allow anonymous submissions'}</span>
          </label>
          {kind === 'poll' && (
            <label className="check-option">
              <input type="checkbox" className="keep-size" {...form.register('show_poll_results')} />
              <span>Show live poll results to residents</span>
            </label>
          )}
        </div>

        <div className="surface box-pad gap-below">
          <strong className="small-text">Form Questions ({fields.length})</strong>
          <FieldList fields={fields} onEdit={(index) => write(index, questionToDraft(fields[index]))} onRemove={removeField} />

          <FieldBuilder question={question} fields={fields} editing={writing.index} onCancel={() => write(null)} />
        </div>

        <div className="actions">
          <BusyButton type="submit" className="btn primary" busy={form.busy}>
            {form.busy ? 'Saving…' : (saved ? 'Save Form' : 'Create Form')}
          </BusyButton>
          <button type="button" className="btn" onClick={() => onClose()}>
            Cancel
          </button>
        </div>
      </Form>
    </div>
  );
}
