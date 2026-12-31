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

import { useMemo } from 'react';
import { listOf, together } from '../../../core/loaded.js';
import { useApi, useRows } from '../../../core/useApi.js';
import { isAgendaFinalized } from './agendaRules.js';
import type { AgendaOut, AgendaPreferencesOut, BacklogItemOut } from '../../../core/apiTypes/index.js';

const SAID = { fallback: 'The backlog could not be loaded.' };

/** The backlog with the agendas, bodies and sections it offers. */
export default function useBacklogData() {
  const backlog = useRows<BacklogItemOut>('/api/agendas/backlog', SAID);
  const all = useRows<AgendaOut>('/api/agendas', SAID);
  const prefs = useApi<AgendaPreferencesOut>('/api/agendas/preferences', SAID);
  const { error: loadError, reload } = together(backlog, all, prefs);
  const agendas = useMemo(() => listOf(all.data).filter((a) => !isAgendaFinalized(a, listOf(prefs.data?.categories))), [all.data, prefs.data]);

  return {
    items: listOf(backlog.data), agendas, bodies: listOf(prefs.data?.bodies), sections: listOf(prefs.data?.sections),
    loaded: Boolean(backlog.data && all.data && prefs.data), loadError, reload,
  };
}
