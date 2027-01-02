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

import React, { useRef } from 'react';
import { useWatch } from 'react-hook-form';
import BusyButton from '../../core/BusyButton.jsx';
import Field from '../../core/Field.jsx';
import Form from '../../core/Form.jsx';
import { amountError } from '../../core/amountFields.js';
import { api } from '../../core/api.js';
import { useAppForm } from '../../core/form.js';
import { refresh } from '../../core/loaded.js';
import { reservePath } from '../../core/reservePaths.js';
import { useToast } from '../../core/toast.jsx';
import { EMPTY_PERIOD, periodPayload, periodToForm } from './periodForm.js';
import type { InputHTMLAttributes, Ref } from 'react';
import type { AppForm } from '../../core/form.js';
import type { StaffSpotPeriodOut } from '../../core/apiTypes/index.js';
import type { FlagKey, PeriodForm, QuestionForm, TextKey } from './periodForm.js';
import type { SpotField, StaffSpotMap, StaffSpotPeriod } from './types.js';

type InputOptions = InputHTMLAttributes<HTMLInputElement> & { hint?: string; 'data-field'?: string };

const PERIODS = '/api/calendar/spots/periods';

function QuestionFields({ form }: { form: AppForm<PeriodForm> }) {
  const questions = useWatch({ control: form.control, name: 'fields' });
  const addQuestion = useRef<HTMLButtonElement>(null);
  const change = (next: QuestionForm[]) => form.set('fields', next);
  const setField = (i: number, patch: Partial<QuestionForm>) => change(questions.map((f, n) => (n === i ? { ...f, ...patch } : f)));
  return (
    <fieldset className="form-section">
      <legend>Questions asked for each spot</legend>
      {questions.map((f, i) => (
        <div key={f.key || `new-${i}`} role="group" aria-label={`Question ${i + 1}`} className="spot-question">
          <div className="field-row">
            <Field label={`Question ${i + 1}`} required>
              {/* A question just added takes the focus; those of a season opened for editing do not. */}
              <input autoFocus={Boolean(f.added)} maxLength={120} value={f.label} onChange={(e) => setField(i, { label: e.target.value })} />
            </Field>
            <Field label="Answer type">
              <select value={f.type} onChange={(e) => setField(i, { type: e.target.value as SpotField['type'] })}>
                <option value="text">Text</option>
                <option value="select">Pick from a list</option>
              </select>
            </Field>
            {f.type === 'select' && (
              <Field label="Choices, separated by commas" required>
                <input value={f.options} onChange={(e) => setField(i, { options: e.target.value })} />
              </Field>
            )}
          </div>
          <div className="form-actions">
            <label className="check"><input type="checkbox" checked={f.required} onChange={(e) => setField(i, { required: e.target.checked })} /> <span>Required</span></label>
            <button type="button" className="btn sm" aria-label={`Remove question ${i + 1}`} onClick={() => { change(questions.filter((_, n) => n !== i)); addQuestion.current?.focus(); }}>Remove</button>
          </div>
        </div>
      ))}
      <div>
        <button ref={addQuestion} type="button" className="btn sm" onClick={() => change([...questions, { key: '', label: '', type: 'text', options: '', required: false, added: true }])}>Add a question</button>
      </div>
    </fieldset>
  );
}

/** Adds a season, day or show, or changes the one in `editing`. */
export default function SpotPeriodForm({ headingRef, editing, maps, periods, onClose }: {
  headingRef: Ref<HTMLHeadingElement>;
  editing: StaffSpotPeriod | null;
  maps: StaffSpotMap[];
  periods: StaffSpotPeriod[];
  onClose: () => void;
}) {
  const showToast = useToast();
  const form = useAppForm({
    values: editing ? periodToForm(editing) : EMPTY_PERIOD,
    record: editing?.id,
    blankAfter: !editing,
    send: async (values) => {
      if (!values.map_ids.length) throw new Error(maps.length ? 'Choose at least one map under Maps on sale.' : 'Add a map under Maps & Layout first.');
      const wrong = amountError({ price_cents: values.price }, ['price_cents']);
      if (wrong) throw wrong;
      return api<StaffSpotPeriodOut>(editing ? `${PERIODS}/${editing.id}` : PERIODS, {
        method: editing ? 'PUT' : 'POST', body: periodPayload(values), opened: editing,
      });
    },
    done: async () => {
      showToast('Saved');
      await refresh('/api/calendar/spots');
      onClose();
    },
  });
  const [linkName, mapIds, payLaterDays, residentsOnly, needsDocument, renewsFrom] = useWatch({
    control: form.control, name: ['link_name', 'map_ids', 'pay_later_days', 'residents_only', 'attachment_required', 'renewals_from_id'],
  });

  const input = (key: TextKey, label: string, { required = true, hint = '', ...props }: InputOptions = {}) => (
    <Field label={label} required={required} hint={hint}>
      <input {...props} {...form.register(key)} />
    </Field>
  );
  const check = (key: FlagKey, label: string) => (
    <label className="check"><input type="checkbox" {...form.register(key)} /> <span>{label}</span></label>
  );

  return (
    <div className="card">
      <h2 ref={headingRef}>{editing ? `Edit ${editing.name}` : 'Add a season, day or show'}</h2>
      <Form of={form} className="form-stack">
        <div className="field-row">
          {input('name', 'Name', { maxLength: 200 })}
          {input('link_name', 'Link name', {
            required: false, maxLength: 80, pattern: '[a-z0-9]+(-[a-z0-9]+)*', title: 'Lowercase letters, numbers and single hyphens',
            hint: `Lowercase letters, numbers and single hyphens. Blank = made from the name. The public page is ${linkName ? reservePath(linkName) : '/reserve/ followed by the link name'}. Seasons with the same link name share one page.`,
          })}
          {input('sales_open_at', 'Sales open', { type: 'datetime-local' })}
          {input('sales_close_at', 'Sales close', { type: 'datetime-local', required: false, hint: 'Blank = when it ends.' })}
          {input('starts_at', 'Starts', { type: 'datetime-local' })}
          {input('ends_at', 'Ends', { type: 'datetime-local' })}
          {input('price', 'Price per spot ($)', { inputMode: 'decimal', 'data-field': 'price_cents' })}
          {input('hold_minutes', 'Hold while filling in (minutes)', { type: 'number', min: 2, max: 120, hint: 'Buyers can ask for the same time again, up to two hours in all.' })}
          {input('pay_later_days', 'Days to pay by check or in person', { type: 'number', min: 0, max: 60, hint: '0 = not offered.' })}
        </div>
        <fieldset className="form-section">
          <legend>Maps on sale (at least one is required)</legend>
          <div>
            {maps.map((m) => (
              <label key={m.id} className="spot-list-item">
                <input type="checkbox" checked={mapIds.includes(m.id)} onChange={(e) => form.set('map_ids', e.target.checked ? [...mapIds, m.id] : mapIds.filter((i) => i !== m.id))} /> {m.name}
              </label>
            ))}
          </div>
          {!maps.length && <p className="muted">Add a map first.</p>}
        </fieldset>
        <QuestionFields form={form} />
        {Number(payLaterDays) > 0 && (
          <Field label="Where and how to pay later (shown to the buyer)">
            <textarea rows={3} maxLength={10000} {...form.register('pay_later_instructions')} />
          </Field>
        )}
        <Field label="Agreement the buyer must accept (optional)">
          <textarea rows={5} maxLength={10000} {...form.register('waiver_text')} />
        </Field>
        {check('residents_only', 'Residents only: online buyers sign in and need an address that the city has verified')}
        {residentsOnly && input('household_limit', 'Most spots for one household', {
          type: 'number', min: 0, max: 100, required: false,
          hint: '0 = no limit. Counts everyone at the same address. Spots you sell at the counter do not count.',
        })}
        <div className="field-row">
          <Field label="Keep spots for those who had them in" hint="Nobody else can reserve them online until the last day to renew.">
            <select {...form.register('renewals_from_id')}>
              <option value="">No season: spots are open to everyone</option>
              {periods.filter((p) => p.id !== editing?.id).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </Field>
          {renewsFrom && input('renewals_until', 'Last day to renew', { type: 'datetime-local' })}
          {renewsFrom && input('renewals_most_seasons', 'Most seasons in a row', {
            type: 'number', min: 0, max: 50, required: false, hint: '0 = no limit. Counts the seasons recorded here.',
          })}
        </div>
        {check('address_required', 'Require an address')}
        {check('attachment_required', 'Require an uploaded document')}
        {needsDocument && input('attachment_label', 'Document to upload', { maxLength: 200 })}
        {check('is_active', 'Turned on')}
        <div className="form-actions">
          <BusyButton type="submit" className="btn primary" busy={form.busy}>Save</BusyButton>
          {editing && <button type="button" className="btn" onClick={onClose}>Cancel editing</button>}
        </div>
      </Form>
    </div>
  );
}
