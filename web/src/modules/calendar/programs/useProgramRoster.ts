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

import { useRef, useState } from 'react';
import { usePagination } from '../../../core/Pagination.jsx';
import { api } from '../../../core/api.js';
import { fetchAllPages } from '../../../core/fetchAllPages.js';
import { withTold } from '../../../core/mailStatus.js';
import { holdFocus } from '../../../core/holdFocus.js';
import { useToast } from '../../../core/toast.jsx';
import type { Program, RegistrationChange, RosterRegistration } from '../types.js';
import type { StaffProgramRegistrationOut } from '../../../core/apiTypes/index.js';

/** One program's participants, and changes to their status and payment. */
export default function useProgramRoster(loadPrograms: () => Promise<void>) {
  const showToast = useToast();
  const [rosterProg, setRosterProg] = useState<Program | null>(null);
  const [roster, setRoster] = useState<RosterRegistration[]>([]);
  const [loadingRoster, setLoadingRoster] = useState(false);
  const [rosterError, setRosterError] = useState('');
  const [busyRegId, setBusyRegId] = useState<number | null>(null);
  const rosterSeqRef = useRef(0);
  const rosterPg = usePagination(roster, 50);

  async function loadRoster(programId: number) {
    const seq = ++rosterSeqRef.current;
    setLoadingRoster(true);
    setRosterError('');
    try {
      const rows = await fetchAllPages<StaffProgramRegistrationOut>(`/api/calendar/programs/${programId}/registrations`);
      if (seq === rosterSeqRef.current) setRoster(rows);
    } catch (err) {
      if (seq !== rosterSeqRef.current) return;
      setRoster([]);
      setRosterError((err as Error).message || 'The roster could not be loaded');
    } finally {
      if (seq === rosterSeqRef.current) setLoadingRoster(false);
    }
  }

  function openRoster(p: Program) {
    // Never show one program's participants under another program's name.
    setRoster([]);
    rosterPg.setPage(1);
    setRosterProg(p);
    void loadRoster(p.id);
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
      if (rosterProg) await loadRoster(rosterProg.id);
      await loadPrograms();
    } catch (err) {
      showToast((err as Error).message, 'error');
    } finally {
      setBusyRegId(null);
      restore();
    }
  }

  return {
    rosterProg, setRosterProg, roster, rosterPg, loadingRoster, rosterError, busyRegId,
    loadRoster, openRoster, updateRegistration,
  };
}
