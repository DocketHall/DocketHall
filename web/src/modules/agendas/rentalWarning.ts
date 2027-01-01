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

import { useCallback } from 'react';
import { api } from '../../core/api.js';
import { counted } from '../../core/words.js';
import { useToast } from '../../core/toast.jsx';
import type { AgendaDetailOut } from '../../core/apiTypes/index.js';

/** Says so when a meeting that was just saved takes a place that is rented then. The server sends the words. */
export function useRentalWarning() {
  const showToast = useToast();
  return useCallback((saved: { rental_warning?: string } | undefined) => {
    if (saved?.rental_warning) showToast(`Saved, but ${saved.rental_warning}. Contact the renter or move the meeting.`, 'error');
  }, [showToast]);
}

/** Copy an agenda and open the copy, saying which of the original's files it does not have. */
export function useCloneAgenda(onNavigate: (hash: string) => void) {
  const showToast = useToast();
  const warnOfRental = useRentalWarning();
  return async (agendaId: number) => {
    const copy = await api<AgendaDetailOut>(`/api/agendas/${agendaId}/clone`, { method: 'POST' });
    warnOfRental(copy);
    if (copy.files_left) showToast(`The items were copied without their files. ${counted(copy.files_left, 'file')} stayed with the original agenda.`, 'ok');
    onNavigate(`#agendas/${copy.id}`);
  };
}
