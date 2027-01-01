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
import { listOf, together } from '../../../core/loaded.js';
import { useApi, useRows } from '../../../core/useApi.js';
import { useFeature } from '../../../core/features.js';
import { categoriesOf } from '../backlog/agendaRules.js';
import type { BacklogItem, UpdateAgenda } from '../types.js';
import type { AgendaDetailOut, AgendaOut, AgendaPreferencesOut, BacklogItemOut } from '../../../core/apiTypes/index.js';

const SAID = { fallback: 'The agenda could not be loaded.' };

/** The agenda on screen, with the preferences, agenda list and backlog matches it needs. */
export default function useAgendaDetail(agendaId: number) {
  const backlogOn = useFeature('agendas', 'backlog');
  const agenda = useApi<AgendaDetailOut>(`/api/agendas/${agendaId}`, SAID);
  const prefs = useApi<AgendaPreferencesOut>('/api/agendas/preferences', SAID);
  const agendas = useRows<AgendaOut>('/api/agendas', SAID);
  const backlog = useRows<BacklogItemOut>(backlogOn ? `/api/agendas/backlog/for-agenda/${agendaId}` : null, SAID);
  const { error: loadError, reload } = together(agenda, prefs, agendas, backlog);
  const loaded = Boolean(prefs.data && agendas.data && (backlog.data || !backlogOn));

  const { change } = agenda;
  const setAgenda = useCallback<UpdateAgenda>((next) => change(typeof next === 'function' ? next : () => next), [change]);

  const backlogMatches = listOf(backlog.data);
  // Other matches than the ones that were dismissed are shown again.
  const [dismissed, setDismissed] = useState<BacklogItem[] | null>(null);

  return {
    agenda: (loaded && agenda.data) || null, setAgenda, loadError, reload,
    agendasList: listOf(agendas.data),
    configuredBodies: listOf(prefs.data?.bodies),
    configuredSections: listOf(prefs.data?.sections),
    configuredCategories: categoriesOf(prefs.data),
    defaultMeetingTime: prefs.data?.meeting_time || '',
    postingNoticeHours: Number(prefs.data?.posting_notice_hours ?? 72),
    backlogMatches: dismissed === backlogMatches ? [] : backlogMatches,
    dismissBacklog: () => setDismissed(backlogMatches),
  };
}
