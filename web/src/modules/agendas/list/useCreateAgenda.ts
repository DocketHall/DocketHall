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

import { api } from '../../../core/api.js';
import { useToast } from '../../../core/toast.jsx';
import { useRentalWarning } from '../rentalWarning.js';
import type { AgendaDetailOut } from '../../../core/apiTypes/index.js';
import type { MinutesForApprovalOut } from '../../../core/apiTypes/index.js';

interface NewAgenda {
  body: string;
  title: string;
  meeting_date: string;
  meeting_time: string;
}

/** The items to take from the board's last meeting, or the template to start with, if any. */
export type StartWith = { item_ids: number[] } | { template_id: number | null };

/** What makes the agenda, and what then warns of a rental and adds the minutes that wait for approval. */
export function useCreateAgenda() {
  const showToast = useToast();
  const warnOfRental = useRentalWarning();

  const create = (agenda: NewAgenda, start: StartWith) => api<AgendaDetailOut>(
    'item_ids' in start ? '/api/agendas/next-meeting' : '/api/agendas', { method: 'POST', body: JSON.stringify({ ...agenda, ...start }) },
  );

  const finish = async (made: AgendaDetailOut, minutesOf?: number) => {
    warnOfRental(made);
    if (!minutesOf) return;
    try {
      await api<MinutesForApprovalOut>(`/api/agendas/${minutesOf}/minutes/send-for-approval`, { method: 'POST', body: JSON.stringify({ target_agenda_id: made.id }) });
    } catch (err) {
      // What a failed request throws is an Error. The agenda itself is there.
      showToast(`The agenda was created, but the minutes were not added: ${(err as Error).message}`, 'error');
    }
  };

  return { create, finish };
}
