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

import BusyButton from '../../../core/BusyButton.jsx';
import Form from '../../../core/Form.jsx';
import { useAppForm } from '../../../core/form.js';
import { validationError } from '../../../core/http.js';
import AnswerTypeOptions from './AnswerTypeOptions.jsx';
import type { CustomField } from '../detailTypes.js';

const formOf = ({ section, type, label, required }: CustomField) => ({ section: section || '', type: type || 'text', label: label || '', required: Boolean(required) });

/** One question of a permit form while it is being changed. */
export default function EditQuestionForm({ question, onSave, onClose }: {
  question: CustomField; onSave: (next: CustomField, was: CustomField) => Promise<unknown>; onClose: () => void;
}) {
  const form = useAppForm({
    values: formOf(question),
    record: question.key,
    send: async (values, { opened }) => {
      if (!values.label.trim()) throw validationError([{ loc: ['body', 'label'], msg: 'Enter the question' }]);
      await onSave({ ...question, ...values }, { ...question, ...opened });
    },
    done: onClose,
  });
  return (
    <Form of={form} className="row">
      <label className="labelled-field">
        <span>Section</span>
        <input {...form.register('section')} />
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
      <div className="item-actions">
        <BusyButton type="submit" className="btn sm primary" busy={form.busy}>Save</BusyButton>
        <button type="button" className="btn sm" onClick={onClose}>Cancel</button>
      </div>
    </Form>
  );
}
