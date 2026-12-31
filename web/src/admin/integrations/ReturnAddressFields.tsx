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
import Field from '../../core/Field.jsx';
import type { PrintMailForm } from './PrintMailCard.jsx';

export default function ReturnAddressFields({ form }: { form: PrintMailForm }) {
  return (
    <div className="row">
      <div className="field field-main">
        <label htmlFor="mail-from-name">Return Name (City / Utility)</label>
        <input id="mail-from-name" placeholder="City Hall Utility Billing" {...form.register('from_name')} />
      </div>
      <Field label="Return Street Address" className="field-main" required>
        <input id="mail-from-line1" placeholder="100 Main St" {...form.register('from_address_line1')} />
      </Field>
      <Field label="City" className="field-sm" required>
        <input id="mail-from-city" placeholder="City" {...form.register('from_city')} />
      </Field>
      <Field label="State" className="input-xs" required>
        <input id="mail-from-state" maxLength={2} placeholder="MN" {...form.register('from_state')} />
      </Field>
      <Field label="ZIP" className="input-xs" required>
        <input id="mail-from-zip" placeholder="55110" {...form.register('from_zip')} />
      </Field>
    </div>
  );
}
