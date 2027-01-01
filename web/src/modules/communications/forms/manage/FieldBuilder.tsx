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

import { useWatch } from 'react-hook-form';
import { CONTACT_TYPES, FIELD_TYPES, otherDates } from './constants.js';
import { hasOptions, type QuestionDraft } from './question.js';
import type { AppForm } from '../../../../core/form.js';
import type { FormField } from '../../types.js';

const options = (types: string[][]) => types.map(([value, text]) => <option key={value} value={value}>{text}</option>);

interface FieldBuilderProps {
  question: AppForm<QuestionDraft>;
  fields: FormField[];
  /** Which question is being changed; null for a new one. */
  editing: number | null;
  onCancel: () => void;
}

export default function FieldBuilder({ question, fields, editing, onCancel }: FieldBuilderProps) {
  const [type, answers] = useWatch({ control: question.control, name: ['type', 'options'] });
  const dates = otherDates(fields, editing);
  const setAnswers = (next: string[]) => question.set('options', next);
  return (
    <div className="card-grid gap-above-sm">
      <label className="labelled-field">
        <span>Section</span>
        <input aria-label="Section name" placeholder="Section (e.g. Application Details)" {...question.register('section')} />
      </label>
      <label className="labelled-field">
        <span>Field format</span>
        <select {...question.register('type')}>
          {options(FIELD_TYPES)}
          <optgroup label="About the person sending the form">{options(CONTACT_TYPES)}</optgroup>
        </select>
      </label>
      <label className="labelled-field">
        <span>Question / Field Label</span>
        <input aria-label="Question / Field Label"
          id="frm-question"
          placeholder="Question / Field Label"
          className="row-full"
          {...question.register('label')}
        />
      </label>
      {CONTACT_TYPES.some(([value]) => value === type) && (
        <p className="field-hint span-all">
          Starts with what the person has already told the city. For somebody else, such as an emergency contact, use Short Text.
        </p>
      )}
      {type === 'date' && dates.length > 0 && (
        <label className="labelled-field">
          <span>Not before</span>
          <select {...question.register('not_before')}>
            <option value="">Any date</option>
            {dates.map((f) => <option key={f.key} value={f.key}>{f.label}</option>)}
          </select>
        </label>
      )}
      {hasOptions(type) && (
        <div className="row-full list-grid">
          <div className="muted small-text strong">Answer Options</div>
          {answers.map((opt, optIdx) => (
            <div key={optIdx} className="icon-row">
              <label className="labelled-field">
                <span>Option</span>
                <input
                  type="text"
                  aria-label={`Option ${optIdx + 1}`}
                  placeholder={`Option ${optIdx + 1}`}
                  value={opt}
                  onChange={(e) => setAnswers(answers.map((item, i) => (i === optIdx ? e.target.value : item)))}
                />
              </label>
              {answers.length > 1 && (
                <button
                  type="button"
                  className="btn sm"
                  aria-label={`Remove Option ${optIdx + 1}`}
                  onClick={() => setAnswers(answers.filter((_, i) => i !== optIdx))}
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
              onClick={() => setAnswers([...answers, ''])}
            >
              + Add Option
            </button>
          </div>
        </div>
      )}
      <label className="check-option">
        <input type="checkbox" className="keep-size" {...question.register('required')} />
        Required
      </label>
      <div className="actions actions-end">
        {editing !== null && (
          <button type="button" className="btn sm" onClick={onCancel}>Cancel Edit</button>
        )}
        <button type="button" className="btn sm" onClick={() => { void question.submit(); }}>
          {editing !== null ? 'Update Question' : '+ Add Question'}
        </button>
      </div>
    </div>
  );
}
