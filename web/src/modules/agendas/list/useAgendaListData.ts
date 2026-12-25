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
import { api, todayIso, toTimeInputValue } from '../../../core/api.js';
import { fetchAllPages } from '../../../core/fetchAllPages.js';
import { dueCount } from '../backlog/dueCount.js';
import type { AgendaCategory, AgendaSummary, BacklogItem, MeetingTemplate, Submission } from '../types.js';
import type { Dispatch, SetStateAction } from 'react';

interface ListSource {
  backlogOn: boolean;
  proposalsOn: boolean;
  onBadge?: (name: string, count: number) => void;
  setBody: Dispatch<SetStateAction<string>>;
  setMeetingTime: Dispatch<SetStateAction<string>>;
}

/** Agendas, preferences, templates and proposals, loaded together and refreshed after AI actions. */
export default function useAgendaListData({ backlogOn, proposalsOn, onBadge, setBody, setMeetingTime }: ListSource) {
  const [agendas, setAgendas] = useState<AgendaSummary[]>([]);
  const [bodies, setBodies] = useState<string[]>([]);
  const [categories, setCategories] = useState([
    { name: 'In-Progress Agendas', warn_on_leave: false },
    { name: 'Finalized Agendas', warn_on_leave: true },
  ]);
  const [templates, setTemplates] = useState<MeetingTemplate[]>([]);
  const [submissions, setSubmissions] = useState<Submission[]>([]);
  const [dueBacklogCount, setDueBacklogCount] = useState(0);
  const [loaded, setLoaded] = useState(false);
  const [loadErr, setLoadErr] = useState('');
  const [subsErr, setSubsErr] = useState('');
  const [notice, setNotice] = useState({ hours: 72, time: '' });

  const loadSubs = useCallback(async () => {
    if (!proposalsOn) return;
    try {
      const subs = await api('/api/agendas/council/submissions');
      setSubmissions(Array.isArray(subs) ? subs : []);
      setSubsErr('');
    } catch (err) {
      // What a failed request or upload throws is an Error.
      setSubsErr((err as Error).message || 'Proposals could not be loaded.');
    }
  }, [proposalsOn]);

  const loadAll = useCallback(async () => {
    const [ags, prefs, tpls, backlog] = await Promise.all([
      fetchAllPages('/api/agendas', { firstPageBare: true }),
      api('/api/agendas/preferences'),
      api('/api/agendas/templates'),
      backlogOn ? fetchAllPages('/api/agendas/backlog', { firstPageBare: true }) : Promise.resolve([]),
    ]);
    const list = Array.isArray(ags) ? ags : [];
    setAgendas(list);
    const bList = Array.isArray(prefs.bodies) ? prefs.bodies : [];
    setBodies(bList);
    setBody(prev => (prev && bList.includes(prev) ? prev : (bList[0] || '')));
    const cats = Array.isArray(prefs.categories) && prefs.categories.length
      ? prefs.categories.map((c: AgendaCategory) => ({ name: c.name, warn_on_leave: !!c.warn_on_leave }))
      : [
          { name: 'In-Progress Agendas', warn_on_leave: false },
          { name: 'Finalized Agendas', warn_on_leave: true },
        ];
    setCategories(cats);
    setNotice({ hours: Number(prefs.posting_notice_hours ?? 72), time: prefs.meeting_time || '' });
    if (prefs.meeting_time) {
      setMeetingTime(prev => prev || toTimeInputValue(prefs.meeting_time));
    }
    setTemplates(Array.isArray(tpls) ? tpls : []);

    const bl = Array.isArray(backlog) ? backlog : [];
    onBadge?.('backlog', dueCount(bl));
    const today = todayIso();
    setDueBacklogCount(bl.filter((b: BacklogItem) => b.todo_status !== 'done' && b.target_date && b.target_date <= today).length);

    setLoaded(true);
    setLoadErr('');

    await loadSubs();
  }, [loadSubs, backlogOn, onBadge, setBody, setMeetingTime]);

  const loadFirst = useCallback(() => loadAll().catch((e) => setLoadErr(e.message || 'Agendas could not be loaded.')), [loadAll]);

  useEffect(() => {
    loadFirst();
  }, [loadFirst]);

  useEffect(() => {
    const onAiAction = () => loadAll().catch(() => {}); // a background refresh: what is on screen stays
    window.addEventListener('dockethall:ai-action', onAiAction);
    return () => window.removeEventListener('dockethall:ai-action', onAiAction);
  }, [loadAll]);

  return {
    agendas, bodies, categories, templates, submissions, dueBacklogCount, loaded, loadErr, setLoadErr,
    subsErr, notice, loadSubs, loadAll, loadFirst,
  };
}
