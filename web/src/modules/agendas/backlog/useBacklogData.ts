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

import { useCallback, useEffect, useState } from 'react';
import { api } from '../../../core/api.js';
import { fetchAllPages } from '../../../core/fetchAllPages.js';
import { isAgendaFinalized } from './agendaRules.js';
import { dueCount } from './dueCount.js';
import type { AgendaSummary, BacklogItem } from '../types.js';

/** The backlog with the agendas, bodies and sections it offers, refreshed after AI actions. */
export default function useBacklogData(onBadge?: (name: string, count: number) => void) {
  const [items, setItems] = useState<BacklogItem[]>([]);
  const [agendas, setAgendas] = useState<AgendaSummary[]>([]);
  const [bodies, setBodies] = useState<string[]>([]);
  const [sections, setSections] = useState<string[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [loadErr, setLoadErr] = useState('');

  const loadAll = useCallback(async () => {
    const [bl, ags, prefs] = await Promise.all([
      fetchAllPages('/api/agendas/backlog', { firstPageBare: true }),
      fetchAllPages('/api/agendas', { firstPageBare: true }),
      api('/api/agendas/preferences'),
    ]);
    const list = Array.isArray(bl) ? bl : [];
    setItems(list);
    onBadge?.('backlog', dueCount(list));
    const cats = Array.isArray(prefs.categories) ? prefs.categories : [];
    setAgendas((Array.isArray(ags) ? ags : []).filter((a: AgendaSummary) => !isAgendaFinalized(a, cats)));
    setBodies(Array.isArray(prefs.bodies) ? prefs.bodies : []);
    setSections(Array.isArray(prefs.sections) ? prefs.sections : []);
    setLoaded(true);
    setLoadErr('');
  }, [onBadge]);

  const loadFirst = useCallback(() => loadAll().catch((e) => setLoadErr(e.message || 'The backlog could not be loaded.')), [loadAll]);

  useEffect(() => {
    loadFirst();
  }, [loadFirst]);

  useEffect(() => {
    const onAiAction = () => loadAll().catch(() => {}); // a background refresh: what is on screen stays
    window.addEventListener('dockethall:ai-action', onAiAction);
    return () => window.removeEventListener('dockethall:ai-action', onAiAction);
  }, [loadAll]);

  return { items, agendas, bodies, sections, loaded, loadErr, setLoadErr, loadAll, loadFirst };
}
