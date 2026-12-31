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
import type { BillForm } from './useCreateBill.js';
import { EMAIL_LENGTH } from '../contactLimits.js';

export default function BillPayerFields({ form }: { form: BillForm }) {
  return (
    <div className="row gap-below">
      <div className="field field-sm">
        <label htmlFor="bill-name">Payer Name</label>
        <input id="bill-name" {...form.register('payer_name')} />
      </div>
      <div className="field field-md">
        <label htmlFor="bill-email">Payer Email (links to My Account)</label>
        <input id="bill-email" type="email" maxLength={EMAIL_LENGTH} autoComplete="email" {...form.register('payer_email')} />
      </div>
      <div className="field field-md">
        <label htmlFor="bill-addr">Service / Property Address</label>
        <input id="bill-addr" {...form.register('service_address')} />
      </div>
    </div>
  );
}
