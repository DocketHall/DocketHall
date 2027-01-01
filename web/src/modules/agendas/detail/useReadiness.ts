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

import { useEffect, useRef } from 'react';
import { useApi } from '../../../core/useApi.js';
import type { Agenda } from '../types.js';
import type { AgendaReadinessOut } from '../../../core/apiTypes/index.js';

/** What a draft still needs before it can be published. Asked again whenever the agenda changes. */
export default function useReadiness(agenda: Agenda | null, wanted: boolean) {
  const { data, error, reload } = useApi<AgendaReadinessOut>(
    agenda && wanted ? `/api/agendas/${agenda.id}/readiness` : null, { fallback: 'The checklist could not be loaded.' },
  );

  const askedFor = useRef<Agenda | null>(null);
  useEffect(() => {
    const before = askedFor.current;
    askedFor.current = wanted ? agenda : null;
    if (before && askedFor.current && before !== agenda) void reload();
  }, [agenda, wanted, reload]);

  return { readiness: data?.problems ? data : null, error, retry: reload };
}
