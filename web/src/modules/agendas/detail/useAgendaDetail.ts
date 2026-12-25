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
import { useFeature } from '../../../core/features.js';
import { fetchAllPages } from '../../../core/fetchAllPages.js';
import { dueCount } from '../backlog/dueCount.js';
import type { Agenda, AgendaCategory, AgendaSummary, BacklogItem } from '../types.js';

/** The agenda on screen, with the preferences, agenda list and backlog matches it needs. */
export default function useAgendaDetail(agendaId: number, onBadge?: (name: string, count: number) => void) {
  const [agenda, setAgenda] = useState<Agenda | null>(null);
  const [loadErr, setLoadErr] = useState('');
  const [agendasList, setAgendasList] = useState<AgendaSummary[]>([]);
  const [configuredBodies, setConfiguredBodies] = useState<string[]>([]);
  const [configuredSections, setConfiguredSections] = useState<string[]>([]);
  const [configuredCategories, setConfiguredCategories] = useState([
    { name: 'In-Progress Agendas', warn_on_leave: false },
    { name: 'Finalized Agendas', warn_on_leave: true },
  ]);
  const [defaultMeetingTime, setDefaultMeetingTime] = useState('');
  const [postingNoticeHours, setPostingNoticeHours] = useState(72);
  const [backlogMatches, setBacklogMatches] = useState<BacklogItem[]>([]);
  const backlogOn = useFeature('agendas', 'backlog');
  const [popupDismissed, setPopupDismissed] = useState(false);

  const loadAll = useCallback(async () => {
    const [ag, prefs, allAgs, backlog, forAgendaBacklog] = await Promise.all([
      api(`/api/agendas/${agendaId}`),
      api('/api/agendas/preferences'),
      fetchAllPages('/api/agendas', { firstPageBare: true }),
      backlogOn ? fetchAllPages('/api/agendas/backlog', { firstPageBare: true }) : Promise.resolve([]),
      backlogOn ? fetchAllPages(`/api/agendas/backlog/for-agenda/${agendaId}`, { firstPageBare: true }) : Promise.resolve([]),
    ]);
    setDefaultMeetingTime(prefs.meeting_time || '');
    setPostingNoticeHours(Number(prefs.posting_notice_hours ?? 72));
    setConfiguredBodies(Array.isArray(prefs.bodies) ? prefs.bodies : []);
    setConfiguredSections(Array.isArray(prefs.sections) ? prefs.sections : []);
    setConfiguredCategories(
      Array.isArray(prefs.categories) && prefs.categories.length
        ? prefs.categories.map((c: AgendaCategory) => ({ name: c.name, warn_on_leave: !!c.warn_on_leave }))
        : [
            { name: 'In-Progress Agendas', warn_on_leave: false },
            { name: 'Finalized Agendas', warn_on_leave: true },
          ],
    );
    setAgendasList(Array.isArray(allAgs) ? allAgs : []);
    onBadge?.('backlog', dueCount(Array.isArray(backlog) ? backlog : []));
    setBacklogMatches(Array.isArray(forAgendaBacklog) ? forAgendaBacklog : []);
    setPopupDismissed(false);
    setAgenda(ag);
    setLoadErr('');
  }, [agendaId, backlogOn, onBadge]);

  const loadFirst = useCallback(() => loadAll().catch((err) => setLoadErr(err.message || 'The agenda could not be loaded.')), [loadAll]);

  useEffect(() => {
    loadFirst();
  }, [loadFirst]);

  useEffect(() => {
    const onAiAction = () => loadAll().catch(() => {}); // a background refresh: what is on screen stays
    window.addEventListener('dockethall:ai-action', onAiAction);
    return () => window.removeEventListener('dockethall:ai-action', onAiAction);
  }, [loadAll]);

  return {
    agenda, setAgenda, loadErr, setLoadErr, agendasList, configuredBodies, configuredSections,
    configuredCategories, defaultMeetingTime, postingNoticeHours, backlogMatches,
    popupDismissed, setPopupDismissed, loadAll, loadFirst,
  };
}
