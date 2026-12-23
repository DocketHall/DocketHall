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
import { useDetailFromUrl } from '../../records/shared/useDetailFromUrl.js';
import { caseToForm } from './caseForms.js';

/** Open and close cases, keeping the URL in step. */
export function useCaseNavigation({ selection, resetCaseDrafts, tab, setTab, queue, initialId, showToast, pushAppUrl }) {
  const { selected, setSelected, setEdit, selectedIdRef } = selection;
  const { items } = queue;

  function openCase(c, pushUrl = true) {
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

  const fetchCase = (id) => api(`/api/complaints/${id}`);

  useDetailFromUrl({
    initialId,
    selectedId: selected?.id,
    items,
    ready: queue.loaded || Boolean(queue.error),
    onOpen: (c) => openCase(c, false),
    onClose: () => closeCase(false),
    fetchOne: fetchCase,
    onError: (err) => showToast(err.message || 'That complaint could not be opened', 'error'),
  });

  async function openById(id) {
    try {
      openCase(items.find((x) => x.id === id) || await fetchCase(id));
    } catch (err) {
      showToast(err.message || 'That complaint could not be opened', 'error');
    }
  }

  return { openCase, closeCase, openById };
}
