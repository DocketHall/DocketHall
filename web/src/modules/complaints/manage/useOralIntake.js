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

import { useState } from 'react';
import { api } from '../../../core/api.js';
import { EMPTY_INTAKE } from './caseForms.js';

/** The oral / staff complaint form. */
export function useOralIntake({ openCase, loadAll, setError, showToast }) {
  const [oralForm, setOralForm] = useState(EMPTY_INTAKE);
  const [savingOral, setSavingOral] = useState(false);

  async function handleLogOral(e) {
    e.preventDefault();
    if (savingOral) return;
    setSavingOral(true);
    setError('oral', null);
    try {
      const created = await api('/api/complaints', {
        method: 'POST',
        body: JSON.stringify(oralForm),
      });
      showToast(`Logged ${created.complaint_number}`, 'ok');
      setOralForm(EMPTY_INTAKE);
      openCase(created);
      await loadAll();
    } catch (err) {
      setError('oral', err);
    } finally {
      setSavingOral(false);
    }
  }

  return { oralForm, setOralForm, savingOral, handleLogOral };
}
