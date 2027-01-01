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
import { usePagination } from '../../../core/Pagination.jsx';
import { api } from '../../../core/api.js';
import { listOf, refresh } from '../../../core/loaded.js';
import { useRows } from '../../../core/useApi.js';
import { withTold } from '../../../core/mailStatus.js';
import { holdFocus } from '../../../core/holdFocus.js';
import { useToast } from '../../../core/toast.jsx';
import type { Program, RegistrationChange, RosterRegistration } from '../types.js';
import type { StaffProgramRegistrationOut } from '../../../core/apiTypes/index.js';

/** One program's participants, and changes to their status and payment. */
export default function useProgramRoster(programs: Program[]) {
  const showToast = useToast();
  const [rosterId, setRosterId] = useState<number | null>(null);
  const rosterProg = programs.find((p) => p.id === rosterId) ?? null;
  const { data, loading, error, reload } = useRows<StaffProgramRegistrationOut>(
    rosterProg && `/api/calendar/programs/${rosterProg.id}/registrations`, { fallback: 'The roster could not be loaded' },
  );
  const roster = listOf(data);
  const [busyRegId, setBusyRegId] = useState<number | null>(null);
  const rosterPg = usePagination(roster, 50);

  function openRoster(p: Program) {
    rosterPg.setPage(1);
    // Pressing Roster again looks for new registrations.
    if (p.id === rosterId) void reload();
    setRosterId(p.id);
  }

  async function updateRegistration(reg: RosterRegistration, patch: RegistrationChange) {
    if (busyRegId) return;
    const restore = holdFocus();
    setBusyRegId(reg.id);
    try {
      const res = await api<StaffProgramRegistrationOut>(`/api/calendar/programs/registrations/${reg.id}`, {
        method: 'PATCH',
        body: JSON.stringify(patch),
      });
      const promoted = res.promoted_registration_number;
      const told = [res.told, promoted && `${promoted} got the place from the waitlist.`].filter(Boolean).join(' ');
      showToast(withTold('Registration updated', { told }), 'ok');
      await refresh('/api/calendar');
    } catch (err) {
      showToast((err as Error).message, 'error');
    } finally {
      setBusyRegId(null);
      restore();
    }
  }

  return {
    rosterProg, closeRoster: () => setRosterId(null), roster, rosterPg, loadingRoster: loading, rosterError: error, busyRegId,
    reloadRoster: reload, openRoster, updateRegistration,
  };
}
