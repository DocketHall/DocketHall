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

import React from 'react';
import { useWatch } from 'react-hook-form';
import RequiredMark from '../../core/RequiredMark.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import Field from '../../core/Field.jsx';
import Form from '../../core/Form.jsx';
import { amountError } from '../../core/amountFields.js';
import { readCents } from '../../core/money.js';
import { api } from '../../core/api.js';
import { useAppForm } from '../../core/form.js';
import { refresh } from '../../core/loaded.js';
import { useToast } from '../../core/toast.jsx';
import SpotAnswerFields from './SpotAnswerFields.jsx';
import type { SpotOrderOut } from '../../core/apiTypes/index.js';
import type { PaperSale, StaffSpotPeriod } from './types.js';
import WordOptions from '../../core/WordOptions.jsx';
import { EMAIL_LENGTH, PHONE_LENGTH } from '../../core/contactLimits.js';
import { counted } from '../../core/words.js';

const EMPTY_SALE: PaperSale = {
  name: '', email: '', phone: '', address: '', payment_method: 'check', payment_ref: '', reduced_price: '', price_reason: '', application_received: false, answers: {},
};

/**
 * Records an application brought in on paper, for the spots selected on the diagram. With none selected it shows
 * nothing, but keeps what was typed.
 */
export default function SpotPaperSaleForm({ period, chosen, spotLabels, onSold }: {
  period: StaffSpotPeriod;
  chosen: number[];
  spotLabels: Map<number, string>;
  onSold: () => void;
}) {
  const showToast = useToast();
  const form = useAppForm({
    values: EMPTY_SALE,
    blankAfter: true,
    guarded: chosen.length > 0,
    send: async ({ answers: typed, reduced_price, ...sale }) => {
      const wrong = amountError({ reduced_price_cents: reduced_price });
      if (wrong) throw wrong;
      try {
        return await api<SpotOrderOut>('/api/calendar/spots/orders', {
          method: 'POST',
          body: { ...sale, reduced_price_cents: readCents(reduced_price), price_reason: reduced_price ? sale.price_reason : '', period_id: period.id, spot_ids: chosen, answers: Object.fromEntries(chosen.filter((id) => typed[id]).map((id) => [id, typed[id]])) },
        });
      } catch (err) {
        void refresh('/api/calendar/spots'); // somebody else may have taken a spot
        throw err;
      }
    },
    done: async () => {
      showToast('Reservation recorded');
      onSold();
      await refresh('/api/calendar/spots');
    },
  });
  const [method, answers, reduced] = useWatch({ control: form.control, name: ['payment_method', 'answers', 'reduced_price'] });
  const free = readCents(reduced) === 0;
  if (!chosen.length) return null;

  return (
    <div className="card">
      <h2>Record a paper application</h2>
      <Form of={form} className="form-stack">
        <Field label="Applicant name" required>
          <input maxLength={200} {...form.register('name')} />
        </Field>
        <div className="field-row">
          <Field label="Email">
            <input type="email" autoComplete="off" maxLength={EMAIL_LENGTH} {...form.register('email')} />
          </Field>
          <Field label="Phone">
            <input type="tel" autoComplete="off" maxLength={PHONE_LENGTH} {...form.register('phone')} />
          </Field>
        </div>
        <Field label="Address">
          <input maxLength={256} {...form.register('address')} />
        </Field>
        <div className="field-row">
          <Field label="Paid by">
            <select {...form.register('payment_method')}>
              <WordOptions kind="payment_method" only={['check', 'cash']} />
            </select>
          </Field>
          <Field label={method === 'check' ? 'Check number' : 'Receipt number'} required={method === 'check' && !free}>
            <input maxLength={128} {...form.register('payment_ref')} />
          </Field>
        </div>
        <div className="field-row">
          <Field label="Reduced price per spot ($)" hint="Only if your fee rules allow it. 0 = free. Blank = the usual price.">
            <input inputMode="decimal" data-field="reduced_price_cents" {...form.register('reduced_price')} />
          </Field>
          {reduced && (
            <Field label="Why the price is reduced" hint="Name the rule, and leave out private details such as income." required>
              <input maxLength={200} {...form.register('price_reason')} />
            </Field>
          )}
        </div>
        {period.fields.length > 0 && chosen.map((id, i) => (
          <fieldset key={id} className="form-section">
            <legend>{spotLabels.get(id)}</legend>
            <SpotAnswerFields
              id={id}
              fields={period.fields}
              values={answers[id]}
              onChange={(values) => form.set('answers', { ...answers, [id]: values })}
              above={i > 0 ? { label: spotLabels.get(chosen[i - 1]), values: answers[chosen[i - 1]] } : null}
            />
          </fieldset>
        ))}
        <label className="check">
          <input type="checkbox" required {...form.register('application_received')} />
          <span>The signed application and the payment are both in hand<RequiredMark /></span>
        </label>
        <div className="form-actions"><BusyButton type="submit" className="btn primary" busy={form.busy}>Record {counted(chosen.length, 'spot')}</BusyButton></div>
      </Form>
    </div>
  );
}
