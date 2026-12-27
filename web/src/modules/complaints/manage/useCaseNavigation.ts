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
import { useDetailFromUrl } from '../../../core/useDetailFromUrl.js';
import { caseToForm } from './caseForms.js';
import type { useToast } from '../../../core/toast.jsx';
import type { useCaseSelection } from './useCaseSelection.js';
import type { Complaint, Thrown } from '../types.js';

/** Open and close cases, keeping the URL in step. */
export function useCaseNavigation({ selection, resetCaseDrafts, tab, setTab, queue, initialId, showToast, pushAppUrl }: {
  selection: ReturnType<typeof useCaseSelection>;
  resetCaseDrafts: () => void;
  tab: string;
  setTab: (tab: string, options?: { skipUrl?: boolean }) => void;
  queue: { items: Complaint[]; loaded: boolean; error: string };
  initialId: number | null;
  showToast: ReturnType<typeof useToast>;
  pushAppUrl: (url: string) => void;
}) {
  const { selected, setSelected, setEdit, selectedIdRef } = selection;
  const { items } = queue;

  function openCase(c: Complaint, pushUrl = true) {
    if (selectedIdRef.current !== c.id) {
      resetCaseDrafts();
      selectedIdRef.current = c.id;
      setSelected(c);
      const form = caseToForm(c);
      setEdit({ base: form, form });
    }
    if (tab !== 'queue') setTab('queue', { skipUrl: true });
    const target = `/app/complaints-manage/${c.id}`;
    if (pushUrl && location.pathname !== target) pushAppUrl(target);
  }

  function closeCase(pushUrl = true) {
    selectedIdRef.current = null;
    setSelected(null);
    setEdit(null);
    resetCaseDrafts();
    if (pushUrl && location.pathname !== '/app/complaints-manage') pushAppUrl('/app/complaints-manage');
  }

  const fetchCase = (id: number) => api<Complaint>(`/api/complaints/${id}`);

  const missing = useDetailFromUrl({
    initialId,
    selectedId: selected?.id,
    items,
    ready: queue.loaded || Boolean(queue.error),
    onOpen: (c: Complaint) => openCase(c, false),
    onClose: () => closeCase(false),
    fetchOne: fetchCase,
    onError: (err: Thrown) => showToast(err.message || 'That complaint could not be opened', 'error'),
  });

  async function openById(id: number) {
    try {
      openCase(items.find((x) => x.id === id) || await fetchCase(id));
    } catch (err) {
      showToast((err as Thrown).message || 'That complaint could not be opened', 'error');
    }
  }

  return { openCase, closeCase, openById, missing };
}
