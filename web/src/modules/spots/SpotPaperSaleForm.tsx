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
import RequiredMark from '../../core/RequiredMark.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import Field from '../../core/Field.jsx';
import FormError from '../../core/FormError.jsx';
import SpotAnswerFields from './SpotAnswerFields.jsx';
import type { ChangeEvent, Dispatch, FormEvent, SetStateAction } from 'react';
import type { PaperSale, SpotAnswers, StaffSpotPeriod } from './types.js';
import WordOptions from '../../core/WordOptions.jsx';
import { EMAIL_LENGTH, PHONE_LENGTH } from '../../core/contactLimits.js';
import { counted } from '../../core/words.js';

/** Records an application brought in on paper, for the spots selected on the diagram. */
export default function SpotPaperSaleForm({ period, chosen, spotLabels, sale, setSale, answers, setAnswers, saleError, busy, onSubmit }: {
  period: StaffSpotPeriod;
  chosen: number[];
  spotLabels: Map<number, string>;
  sale: PaperSale;
  setSale: (sale: PaperSale) => void;
  answers: Record<number, SpotAnswers>;
  setAnswers: Dispatch<SetStateAction<Record<number, SpotAnswers>>>;
  saleError: unknown;
  busy: boolean;
  onSubmit: (e: FormEvent) => void;
}) {
  const typed = (key: Exclude<keyof PaperSale, 'application_received'>) => ({ value: sale[key], onChange: (e: ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setSale({ ...sale, [key]: e.target.value }) });

  return (
    <div className="card">
      <h2>Record a paper application</h2>
      <form className="form-stack" onSubmit={onSubmit}>
        <Field label="Applicant name" required>
          <input name="name" maxLength={200} {...typed('name')} />
        </Field>
        <div className="field-row">
          <Field label="Email">
            <input name="email" type="email" autoComplete="off" maxLength={EMAIL_LENGTH} {...typed('email')} />
          </Field>
          <Field label="Phone">
            <input name="phone" type="tel" autoComplete="off" maxLength={PHONE_LENGTH} {...typed('phone')} />
          </Field>
        </div>
        <Field label="Address">
          <input name="address" maxLength={256} {...typed('address')} />
        </Field>
        <div className="field-row">
          <Field label="Paid by">
            <select name="payment_method" {...typed('payment_method')}>
              <WordOptions kind="payment_method" only={['check', 'cash']} />
            </select>
          </Field>
          <Field label={sale.payment_method === 'check' ? 'Check number' : 'Receipt number'} required={sale.payment_method === 'check'}>
            <input name="payment_ref" maxLength={128} {...typed('payment_ref')} />
          </Field>
        </div>
        {period.fields.length > 0 && chosen.map((id, i) => (
          <fieldset key={id} className="form-section">
            <legend>{spotLabels.get(id)}</legend>
            <SpotAnswerFields
              id={id}
              fields={period.fields}
              values={answers[id]}
              onChange={(values) => setAnswers((a) => ({ ...a, [id]: values }))}
              above={i > 0 ? { label: spotLabels.get(chosen[i - 1]), values: answers[chosen[i - 1]] } : null}
            />
          </fieldset>
        ))}
        <label className="check">
          <input type="checkbox" name="application_received" required checked={sale.application_received} onChange={(e) => setSale({ ...sale, application_received: e.target.checked })} />
          <span>The signed application and the payment are both in hand<RequiredMark /></span>
        </label>
        <FormError error={saleError} />
        <div className="form-actions"><BusyButton type="submit" className="btn primary" busy={busy}>Record {counted(chosen.length, 'spot')}</BusyButton></div>
      </form>
    </div>
  );
}
