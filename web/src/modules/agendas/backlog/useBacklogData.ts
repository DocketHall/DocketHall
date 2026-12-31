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

import { useCallback, useState } from 'react';
import { useAssistantChanges } from '../../../core/assistantChanges.js';
import { useLoad } from '../../../core/useLoad.js';
import { api } from '../../../core/api.js';
import { fetchAllPages } from '../../../core/fetchAllPages.js';
import { isAgendaFinalized } from './agendaRules.js';
import type { AgendaSummary, BacklogItem } from '../types.js';
import type { AgendaOut, AgendaPreferencesOut, BacklogItemOut } from '../../../core/apiTypes/index.js';

/** The backlog with the agendas, bodies and sections it offers, refreshed after AI actions. */
export default function useBacklogData() {
  const [items, setItems] = useState<BacklogItem[]>([]);
  const [agendas, setAgendas] = useState<AgendaSummary[]>([]);
  const [bodies, setBodies] = useState<string[]>([]);
  const [sections, setSections] = useState<string[]>([]);
  const [loaded, setLoaded] = useState(false);

  const loadAll = useCallback(async () => {
    const [bl, ags, prefs] = await Promise.all([
      fetchAllPages<BacklogItemOut>('/api/agendas/backlog', { firstPageBare: true }),
      fetchAllPages<AgendaOut>('/api/agendas', { firstPageBare: true }),
      api<AgendaPreferencesOut>('/api/agendas/preferences'),
    ]);
    const list = Array.isArray(bl) ? bl : [];
    setItems(list);
    const cats = Array.isArray(prefs.categories) ? prefs.categories : [];
    setAgendas((Array.isArray(ags) ? ags : []).filter((a: AgendaSummary) => !isAgendaFinalized(a, cats)));
    setBodies(Array.isArray(prefs.bodies) ? prefs.bodies : []);
    setSections(Array.isArray(prefs.sections) ? prefs.sections : []);
    setLoaded(true);
  }, []);

  const { loading, loadError, reload } = useLoad(loadAll, 'The backlog could not be loaded.');
  useAssistantChanges(loadAll);

  return { items, agendas, bodies, sections, loaded, loading, loadError, reload, loadAll };
}
