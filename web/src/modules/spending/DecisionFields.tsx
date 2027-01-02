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

import type { ComponentPropsWithRef } from 'react';
import Field from '../../core/Field.jsx';

export interface DecisionValues {
  decided_on: string;
  reference: string;
  limit: string;
  no_limit: boolean;
  month_limit: string;
  quarter_limit: string;
}

export const EMPTY_DECISION: DecisionValues = { decided_on: '', reference: '', limit: '', no_limit: false, month_limit: '', quarter_limit: '' };

/** What is sent: a limit that was typed before the box was checked does not count. */
export const decisionSent = <T extends DecisionValues>(values: T): T => (values.no_limit ? { ...values, limit: '' } : values);

/** What the council decided: when, by which motion, and the limit or that there is none. */
export default function DecisionFields({ register, noLimit, dateLabel, limitLabel }: {
  register: (name: keyof DecisionValues) => ComponentPropsWithRef<'input'>;
  noLimit: boolean;
  dateLabel: string;
  limitLabel: string;
}) {
  return (
    <>
      <div className="field-row">
        <Field label={dateLabel} required>
          <input type="date" {...register('decided_on')} />
        </Field>
        <Field label="Motion or Resolution" hint="As the minutes have it, such as Resolution 12, regular meeting." required>
          <input maxLength={300} {...register('reference')} />
        </Field>
        {!noLimit && (
          <Field label={limitLabel} required>
            <input inputMode="decimal" maxLength={32} placeholder="$1,500.00" {...register('limit')} />
          </Field>
        )}
      </div>
      <label className="check"><input type="checkbox" {...register('no_limit')} /><span>No limit was set</span></label>
      <div className="field-row">
        <Field label="Most per Month (optional)" hint="More in one calendar month asks for a reason.">
          <input inputMode="decimal" maxLength={32} {...register('month_limit')} />
        </Field>
        <Field label="Most per Quarter (optional)">
          <input inputMode="decimal" maxLength={32} {...register('quarter_limit')} />
        </Field>
      </div>
    </>
  );
}
