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

import { useEffect } from 'react';
import { listOf, together } from '../../../core/loaded.js';
import { useApi, useRows } from '../../../core/useApi.js';
import { categoriesOf } from '../backlog/agendaRules.js';
import { dueCount } from '../backlog/dueCount.js';
import type {
  AgendaOut,
  AgendaPreferencesOut,
  AgendaTemplateOut,
  BacklogItemOut,
  CouncilSubmissionDetailOut,
} from '../../../core/apiTypes/index.js';

interface ListSource {
  backlogOn: boolean;
  proposalsOn: boolean;
  onBadge?: (name: string, count: number) => void;
}

const SAID = { fallback: 'Agendas could not be loaded.' };

/** Agendas, preferences, templates and to-dos, shown together, and the proposals. */
export default function useAgendaListData({ backlogOn, proposalsOn, onBadge }: ListSource) {
  const agendas = useRows<AgendaOut>('/api/agendas', SAID);
  const prefs = useApi<AgendaPreferencesOut>('/api/agendas/preferences', SAID);
  const templates = useApi<AgendaTemplateOut[]>('/api/agendas/templates', SAID);
  const backlog = useRows<BacklogItemOut>(backlogOn ? '/api/agendas/backlog' : null, SAID);
  const { error: loadError, reload } = together(agendas, prefs, templates, backlog);
  const subs = useApi<CouncilSubmissionDetailOut[]>(proposalsOn ? '/api/agendas/council/submissions' : null, { fallback: 'Proposals could not be loaded.' });

  const waiting = subs.data?.length;
  useEffect(() => {
    if (waiting !== undefined) onBadge?.('council_submissions', waiting);
  }, [waiting, onBadge]);

  return {
    agendas: listOf(agendas.data), bodies: listOf(prefs.data?.bodies), proposalBodies: listOf(prefs.data?.proposal_bodies),
    categories: categoriesOf(prefs.data), templates: listOf(templates.data), submissions: listOf(subs.data),
    dueBacklogCount: dueCount(listOf(backlog.data)),
    loaded: Boolean(agendas.data && prefs.data && templates.data && (backlog.data || !backlogOn)), loadError, reload,
    subsErr: subs.error, retrySubs: subs.reload,
  };
}
