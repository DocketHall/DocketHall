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

import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../../../../core/api.js';

export function useDirectoryData(resourcesOn) {
  const [contacts, setContacts] = useState([]);
  const [faqs, setFaqs] = useState([]);
  const [resources, setResources] = useState([]);
  const [boards, setBoards] = useState([]);
  const [locations, setLocations] = useState([]);
  const [loadError, setLoadError] = useState('');
  // The records as they were opened, so that saving sends only what was changed.
  const openedRef = useRef(/** @type {Record<string, any>} */ ({}));
  const loadAll = useCallback(async () => {
    /** @type {Array<[string, string, (rows: any[]) => void]>} */ const lists = [
      ['Staff & Council', '/api/directory/contacts', setContacts],
      ['FAQs', '/api/directory/faqs', setFaqs],
      ...(resourcesOn ? /** @type {Array<[string, string, (rows: any[]) => void]>} */ ([['Local Business & Resources', '/api/directory/resources', setResources]]) : []),
      ['Boards & Commissions', '/api/directory/boards', setBoards],
      ['Locations & Parks', '/api/directory/locations', setLocations],
    ];
    const results = await Promise.allSettled(lists.map(([, path]) => api(path)));
    const failed = [];
    results.forEach((res, i) => {
      const [label, , setRows] = lists[i];
      if (res.status === 'fulfilled') setRows(Array.isArray(res.value) ? res.value : []);
      else failed.push(`${label} (${res.reason?.message || 'server error'})`);
    });
    setLoadError(failed.join(', '));
  }, [resourcesOn]);

  useEffect(() => { loadAll(); }, [loadAll]);

  useEffect(() => {
    const onAiAction = () => loadAll().catch(() => {}); // a background refresh: what is on screen stays
    window.addEventListener('dockethall:ai-action', onAiAction);
    return () => window.removeEventListener('dockethall:ai-action', onAiAction);
  }, [loadAll]);

  return { openedRef, loadAll, contacts, setContacts, faqs, setFaqs, resources, setResources, boards, setBoards, locations, setLocations, loadError, setLoadError };
}
