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
import { useOpenRecord } from '../../../core/address.js';
import { useDetailFromUrl } from '../../../core/useDetailFromUrl.js';
import { caseToForm } from './caseForms.js';
import type { useCaseSelection } from './useCaseSelection.js';
import type { Complaint } from '../types.js';
import type { StaffComplaintOut } from '../../../core/apiTypes/index.js';

/** Open the case in the address. `openCase` and `closeCase` change the address, or ask first when something is unsaved. */
export function useCaseNavigation({ selection, resetCaseDrafts, queue }: {
  selection: ReturnType<typeof useCaseSelection>;
  resetCaseDrafts: () => void;
  queue: { items: Complaint[]; loaded: boolean; error: string };
}) {
  const { selected, setSelected, setEdit, selectedIdRef } = selection;
  const { items } = queue;

  const [openId, openRecord] = useOpenRecord('complaints-manage');

  function show(c: Complaint | null) {
    if (c && selectedIdRef.current === c.id) return;
    resetCaseDrafts();
    selectedIdRef.current = c?.id ?? null;
    setSelected(c);
    const form = c && caseToForm(c);
    setEdit(form && { base: form, form });
  }

  const fetchCase = (id: number) => api<StaffComplaintOut>(`/api/complaints/${id}`);

  const opened = useDetailFromUrl({
    id: openId,
    selectedId: selected?.id,
    items,
    ready: queue.loaded || Boolean(queue.error),
    onOpen: show,
    onClose: () => show(null),
    fetchOne: fetchCase,
  });

  return {
    opened,
    openCase: (id: number) => openRecord(id),
    closeCase: () => openRecord(null),
    /** After a case was logged. */
    showCreated: (c: Complaint) => { show(c); openRecord(c.id, { saved: true }); },
    /** After the open case was deleted. */
    leaveDeleted: () => openRecord(null, { saved: true }),
  };
}
