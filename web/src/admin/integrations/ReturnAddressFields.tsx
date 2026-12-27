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
import type { PrintMail } from './usePrintMail.js';

export default function ReturnAddressFields({ mail }: { mail: PrintMail }) {
  const {
    fromName, setFromName, fromLine1, setFromLine1, fromCity, setFromCity, fromState, setFromState,
    fromZip, setFromZip,
  } = mail;
  return (
    <div className="row">
      <div className="field field-main">
        <label htmlFor="mail-from-name">Return Name (City / Utility)</label>
        <input id="mail-from-name" placeholder="City Hall Utility Billing" value={fromName} onChange={(e) => setFromName(e.target.value)} />
      </div>
      <Field label="Return Street Address" className="field-main" required>
        <input id="mail-from-line1" placeholder="100 Main St" value={fromLine1} onChange={(e) => setFromLine1(e.target.value)} />
      </Field>
      <Field label="City" className="field-sm" required>
        <input id="mail-from-city" placeholder="City" value={fromCity} onChange={(e) => setFromCity(e.target.value)} />
      </Field>
      <Field label="State" className="input-xs" required>
        <input id="mail-from-state" maxLength={2} placeholder="MN" value={fromState} onChange={(e) => setFromState(e.target.value)} />
      </Field>
      <Field label="ZIP" className="input-xs" required>
        <input id="mail-from-zip" placeholder="55110" value={fromZip} onChange={(e) => setFromZip(e.target.value)} />
      </Field>
    </div>
  );
}
