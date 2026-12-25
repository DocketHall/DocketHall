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

import React, { useState } from 'react';
import { api } from '../../../core/api.js';
import { errorFields } from '../../../core/FormError.jsx';
import { useToast } from '../../../core/toast.jsx';

/** Saving a fee typed into the facility table, and showing why one was refused. */
export default function useFacilityFees(load) {
  const showToast = useToast();
  // Refused fees in the table, by input id.
  const [feeErrors, setFeeErrors] = useState({});

  const saveFee = async (input, fac, key, label) => {
    const before = fac[key] || '';
    const next = input.value.trim();
    const cell = `facility-${fac.id}-${key}`;
    setFeeErrors((errors) => ({ ...errors, [cell]: '' }));
    if (next === before) return;
    try {
      await api(`/api/calendar/facilities/${fac.id}`, { method: 'PATCH', body: JSON.stringify({ [key]: next }) });
      showToast(`Updated ${fac.name} ${label}`, 'ok');
    } catch (err) {
      // A fee the server cannot read stays in its box, with the reason under it, to be corrected.
      if (errorFields(err).some((f) => f.name === key)) {
        setFeeErrors((errors) => ({ ...errors, [cell]: err.message }));
        return;
      }
      input.value = before;
      showToast(`${fac.name} ${label} was not changed: ${err.message}`, 'error');
      return;
    }
    await load();
  };

  const feeErrorProps = (fac, key) => {
    const cell = `facility-${fac.id}-${key}`;
    return feeErrors[cell] ? { 'aria-invalid': true, 'aria-describedby': `${cell}-error` } : {};
  };
  const feeError = (fac, key) => {
    const cell = `facility-${fac.id}-${key}`;
    return feeErrors[cell] ? <div id={`${cell}-error`} className="form-error" role="alert">{feeErrors[cell]}</div> : null;
  };

  return { saveFee, feeErrorProps, feeError };
}
