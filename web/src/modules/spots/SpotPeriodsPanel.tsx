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

import React, { useRef, useState } from 'react';
import BusyButton from '../../core/BusyButton.jsx';
import DataTable from '../../core/DataTable.jsx';
import Field from '../../core/Field.jsx';
import FormError from '../../core/FormError.jsx';
import { amountError } from '../../core/amountFields.js';
import { centsToAmount, formatCents, readCents } from '../../core/money.js';
import { api } from '../../core/api.js';
import { refresh } from '../../core/loaded.js';
import { useToast } from '../../core/toast.jsx';
import PageLinks from '../../core/PageLinks.jsx';
import { reservePath } from '../../core/reservePaths.js';
import RowActions from '../../core/RowActions.jsx';
import { useViewFocus } from '../../core/useViewFocus.js';
import { useEditAddress } from '../../core/useEditAddress.js';
import type { FormEvent, InputHTMLAttributes } from 'react';
import type { StaffSpotMap, StaffSpotPeriod, SpotField } from './types.js';
import { span, wallTime } from './saleDates.js';
import type { DeletedOut, StaffSpotPeriodOut } from '../../core/apiTypes/index.js';

type InputOptions = InputHTMLAttributes<HTMLInputElement> & { hint?: string };

const BASE = '/api/calendar/spots';

/** Whether residents can buy now, and if not, why. */
function saleStatus(p: StaffSpotPeriod) {
  if (!p.is_active) return 'Off';
  if (p.sales_closed) return 'Sales closed';
  if (!p.on_sale) return 'Not open yet';
  return p.has_shown_map ? 'On sale' : 'Hidden: none of its maps is shown to the public';
}

interface QuestionForm {
  key: string;
  label: string;
  type: SpotField['type'];
  options: string;
  required: boolean;
  /** Set on a question just added, so that it takes the focus. */
  added?: boolean;
}

/** The period as the form holds it: numbers are text once typed. */
interface PeriodForm {
  name: string;
  sales_open_at: string;
  sales_close_at: string;
  starts_at: string;
  ends_at: string;
  price: string;
  hold_minutes: number | string;
  fields: QuestionForm[];
  waiver_text: string;
  address_required: boolean;
  attachment_required: boolean;
  attachment_label: string;
  is_active: boolean;
  map_ids: number[];
  pay_later_days: number | string;
  pay_later_instructions: string;
  link_name: string;
  residents_only: boolean;
  household_limit: number | string;
}

type FlagKey = 'residents_only' | 'address_required' | 'attachment_required' | 'is_active';
type TextKey = Exclude<keyof PeriodForm, FlagKey | 'fields' | 'map_ids'>;

const EMPTY: PeriodForm = {
  name: '', sales_open_at: '', sales_close_at: '', starts_at: '', ends_at: '', price: '', hold_minutes: 10, fields: [], waiver_text: '',
  address_required: false, attachment_required: false, attachment_label: '', is_active: true, map_ids: [],
  pay_later_days: 0, pay_later_instructions: '', link_name: '', residents_only: false, household_limit: 0,
};

function toForm(p: StaffSpotPeriod): PeriodForm {
  return {
    ...EMPTY, ...p, sales_close_at: p.sales_close_at || '', price: centsToAmount(p.price_cents),
    fields: p.fields.map((f) => ({ ...f, options: (f.options || []).join(', ') })),
  };
}

/** A stable key for a new question, made from its label. */
function fieldKey(label: string, taken: Set<string>) {
  const base = label.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^[^a-z]+|_+$/g, '').slice(0, 30) || 'field';
  let key = base;
  for (let n = 2; taken.has(key); n += 1) key = `${base}_${n}`;
  return key;
}

export function periodPayload(form: PeriodForm) {
  const taken = new Set(form.fields.map((f) => f.key).filter(Boolean));
  const fields = form.fields.map((f) => {
    const key = f.key || fieldKey(f.label, taken);
    taken.add(key);
    return {
      key, label: f.label.trim(), type: f.type, required: Boolean(f.required),
      options: f.type === 'select' ? f.options.split(',').map((o) => o.trim()).filter(Boolean) : [],
    };
  });
  return {
    name: form.name, sales_open_at: form.sales_open_at, sales_close_at: form.sales_close_at || '',
    starts_at: form.starts_at, ends_at: form.ends_at,
    price_cents: readCents(form.price), hold_minutes: Number(form.hold_minutes), fields,
    waiver_text: form.waiver_text, address_required: form.address_required,
    attachment_required: form.attachment_required, attachment_label: form.attachment_label,
    is_active: form.is_active, map_ids: form.map_ids,
    pay_later_days: Number(form.pay_later_days) || 0, pay_later_instructions: form.pay_later_instructions || '',
    link_name: (form.link_name || '').trim(),
    residents_only: Boolean(form.residents_only), household_limit: form.residents_only ? Number(form.household_limit) || 0 : 0,
  };
}

export default function SpotPeriodsPanel({ maps, periods }: { maps: StaffSpotMap[]; periods: StaffSpotPeriod[] }) {
  const showToast = useToast();
  const [editing, setEditing] = useState<number | null>(null);
  const [form, setForm] = useState(EMPTY);
  const [opened, setOpened] = useState<object | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const heading = useViewFocus(editing);
  const addQuestion = useRef<HTMLButtonElement>(null);
  const set = (patch: Partial<PeriodForm>) => setForm((f) => ({ ...f, ...patch }));
  const setField = (i: number, patch: Partial<QuestionForm>) => set({ fields: form.fields.map((f, n) => (n === i ? { ...f, ...patch } : f)) });

  /** Resolves to whether it worked. A refusal is a toast, unless `onError` shows it in a form. */
  async function run(action: () => Promise<unknown>, done: string, onError: (err: unknown) => void = (err) => showToast((err as Error).message, 'error')) {
    setBusy(true);
    try {
      await action();
      showToast(done);
      await refresh('/api/calendar/spots');
      return true;
    } catch (err) {
      onError(err);
      return false;
    } finally {
      setBusy(false);
    }
  }

  function startOver() {
    setEditing(null);
    setOpened(null);
    setForm(EMPTY);
    setError(null);
  }

  function startEdit(p: StaffSpotPeriod) {
    setEditing(p.id);
    setOpened(p);
    setForm(toForm(p));
    setError(null);
  }

  useEditAddress('season', { rows: periods, editingId: editing, open: startEdit, close: startOver });

  async function save(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (!form.map_ids.length) {
      setError(new Error(maps.length ? 'Choose at least one map under Maps on sale.' : 'Add a map under Maps & Layout first.'));
      return;
    }
    const wrong = amountError({ price_cents: form.price }, ['price_cents']);
    if (wrong) {
      setError(wrong);
      return;
    }
    const ok = await run(
      () => api(editing ? `${BASE}/periods/${editing}` : `${BASE}/periods`, { method: editing ? 'PUT' : 'POST', body: periodPayload(form), opened }),
      'Saved',
      setError,
    );
    if (ok) startOver();
  }

  const input = (key: TextKey, label: string, { required = true, hint = '', ...props }: InputOptions = {}) => (
    <Field label={label} required={required} hint={hint}>
      <input name={key} value={form[key]} onChange={(e) => set({ [key]: e.target.value })} {...props} />
    </Field>
  );
  const check = (key: FlagKey, label: string) => (
    <label className="check"><input type="checkbox" name={key} checked={form[key]} onChange={(e) => set({ [key]: e.target.checked })} /> <span>{label}</span></label>
  );

  return (
    <>
      <div className="card">
        <h2>Seasons &amp; Sales</h2>
        {!periods.length ? <p className="muted">Nothing is on sale yet.</p> : (
          <div role="region" aria-label="Seasons and sales" tabIndex={0} className="scroll-x">
            <DataTable aria-label="Seasons and sales">
              <thead><tr><th scope="col">Name</th><th scope="col">Sales open</th><th scope="col">Sales close</th><th scope="col">Runs</th><th scope="col">Price</th><th scope="col">Status</th><th scope="col">Actions</th></tr></thead>
              <tbody>
                {periods.map((p) => (
                  <tr key={p.id}>
                    <td><strong>{p.name}</strong></td>
                    <td>{wallTime(p.sales_open_at)}</td>
                    <td>{p.sales_close_at ? wallTime(p.sales_close_at) : 'When it ends'}</td>
                    <td>{span(p)}</td>
                    <td>{formatCents(p.price_cents)}</td>
                    <td>{saleStatus(p)}</td>
                    <td>
                      <RowActions label={`More actions for ${p.name}`}>
                      <PageLinks path={reservePath(p.link_name)} name={p.name} />
                      <button type="button" className="btn sm" aria-label={`Edit ${p.name}`} onClick={() => startEdit(p)}>Edit</button>
                      <BusyButton className="btn sm" busy={busy} aria-label={`Copy ${p.name} to next year`} onClick={() => run(() => api<StaffSpotPeriodOut>(`${BASE}/periods/${p.id}/copy`, { method: 'POST' }), 'Copied. Review it, then turn it on.')}>Copy to next year</BusyButton>
                      <BusyButton className="btn sm danger" busy={busy} aria-label={`Delete ${p.name}`} onClick={() => run(() => api<DeletedOut>(`${BASE}/periods/${p.id}`, { method: 'DELETE' }), 'Deleted')}>Delete</BusyButton>
                    </RowActions>
                  </td>
                  </tr>
                ))}
              </tbody>
            </DataTable>
          </div>
        )}
      </div>

      <div className="card">
        <h2 ref={heading}>{editing ? `Edit ${periods.find((p) => p.id === editing)?.name || ''}` : 'Add a season, day or show'}</h2>
        <form className="form-stack" onSubmit={save}>
          <div className="field-row">
            {input('name', 'Name', { maxLength: 200 })}
            {input('link_name', 'Link name', {
              required: false, maxLength: 80, pattern: '[a-z0-9]+(-[a-z0-9]+)*', title: 'Lowercase letters, numbers and single hyphens',
              hint: `Lowercase letters, numbers and single hyphens. Blank = made from the name. The public page is ${form.link_name ? reservePath(form.link_name) : '/reserve/ followed by the link name'}. Seasons with the same link name share one page.`,
            })}
            {input('sales_open_at', 'Sales open', { type: 'datetime-local' })}
            {input('sales_close_at', 'Sales close', { type: 'datetime-local', required: false, hint: 'Blank = when it ends.' })}
            {input('starts_at', 'Starts', { type: 'datetime-local' })}
            {input('ends_at', 'Ends', { type: 'datetime-local' })}
            {input('price', 'Price per spot ($)', { inputMode: 'decimal', name: 'price_cents' })}
            {input('hold_minutes', 'Hold while filling in (minutes)', { type: 'number', min: 2, max: 120, hint: 'Buyers can ask for the same time again, up to two hours in all.' })}
            {input('pay_later_days', 'Days to pay by check or in person', { type: 'number', min: 0, max: 60, hint: '0 = not offered.' })}
          </div>
          <fieldset className="form-section">
            <legend>Maps on sale (at least one is required)</legend>
            <div>
              {maps.map((m) => (
                <label key={m.id} className="spot-list-item">
                  <input type="checkbox" checked={form.map_ids.includes(m.id)} onChange={(e) => set({ map_ids: e.target.checked ? [...form.map_ids, m.id] : form.map_ids.filter((i) => i !== m.id) })} /> {m.name}
                </label>
              ))}
            </div>
            {!maps.length && <p className="muted">Add a map first.</p>}
          </fieldset>
          <fieldset className="form-section">
            <legend>Questions asked for each spot</legend>
            {form.fields.map((f, i) => (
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
                  <button type="button" className="btn sm" aria-label={`Remove question ${i + 1}`} onClick={() => { set({ fields: form.fields.filter((_, n) => n !== i) }); addQuestion.current?.focus(); }}>Remove</button>
                </div>
              </div>
            ))}
            <div>
              <button ref={addQuestion} type="button" className="btn sm" onClick={() => set({ fields: [...form.fields, { key: '', label: '', type: 'text', options: '', required: false, added: true }] })}>Add a question</button>
            </div>
          </fieldset>
          {Number(form.pay_later_days) > 0 && (
            <Field label="Where and how to pay later (shown to the buyer)">
              <textarea name="pay_later_instructions" rows={3} maxLength={10000} value={form.pay_later_instructions} onChange={(e) => set({ pay_later_instructions: e.target.value })} />
            </Field>
          )}
          <Field label="Agreement the buyer must accept (optional)">
            <textarea name="waiver_text" rows={5} maxLength={10000} value={form.waiver_text} onChange={(e) => set({ waiver_text: e.target.value })} />
          </Field>
          {check('residents_only', 'Residents only: online buyers sign in and need an address that the city has verified')}
          {form.residents_only && input('household_limit', 'Most spots for one household', {
            type: 'number', min: 0, max: 100, required: false,
            hint: '0 = no limit. Counts everyone at the same address. Spots you sell at the counter do not count.',
          })}
          {check('address_required', 'Require an address')}
          {check('attachment_required', 'Require an uploaded document')}
          {form.attachment_required && input('attachment_label', 'Document to upload', { maxLength: 200 })}
          {check('is_active', 'Turned on')}
          <FormError error={error} />
          <div className="form-actions">
            <BusyButton type="submit" className="btn primary" busy={busy}>Save</BusyButton>
            {editing && <button type="button" className="btn" onClick={startOver}>Cancel editing</button>}
          </div>
        </form>
      </div>
    </>
  );
}
