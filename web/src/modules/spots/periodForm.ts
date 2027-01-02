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

import { centsToAmount, readCents } from '../../core/money.js';
import type { SpotField, StaffSpotPeriod } from './types.js';

export interface QuestionForm {
  key: string;
  label: string;
  type: SpotField['type'];
  options: string;
  required: boolean;
  /** Set on a question just added, so that it takes the focus. */
  added?: boolean;
}

/** The period as the form holds it: numbers are text once typed. */
export interface PeriodForm {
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
  renewals_from_id: number | string;
  renewals_until: string;
  renewals_most_seasons: number | string;
}

export type FlagKey = 'residents_only' | 'address_required' | 'attachment_required' | 'is_active';
export type TextKey = Exclude<keyof PeriodForm, FlagKey | 'fields' | 'map_ids'>;

export const EMPTY_PERIOD: PeriodForm = {
  name: '', sales_open_at: '', sales_close_at: '', starts_at: '', ends_at: '', price: '', hold_minutes: 10, fields: [], waiver_text: '',
  address_required: false, attachment_required: false, attachment_label: '', is_active: true, map_ids: [],
  pay_later_days: 0, pay_later_instructions: '', link_name: '', residents_only: false, household_limit: 0,
  renewals_from_id: '', renewals_until: '', renewals_most_seasons: 0,
};

export function periodToForm(p: StaffSpotPeriod): PeriodForm {
  const own = Object.fromEntries(Object.keys(EMPTY_PERIOD).filter((key) => key in p).map((key) => [key, p[key as keyof StaffSpotPeriod]]));
  return {
    ...EMPTY_PERIOD, ...own, sales_close_at: p.sales_close_at || '', renewals_from_id: p.renewals_from_id ?? '', price: centsToAmount(p.price_cents),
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
    ...(form.renewals_from_id
      ? { renewals_from_id: Number(form.renewals_from_id), renewals_until: form.renewals_until, renewals_most_seasons: Number(form.renewals_most_seasons) || 0 }
      : { renewals_from_id: null, renewals_until: '', renewals_most_seasons: 0 }),
  };
}
