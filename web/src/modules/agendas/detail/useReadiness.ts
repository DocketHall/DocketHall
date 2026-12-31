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
import type { Agenda, Readiness } from '../types.js';
import type { AgendaReadinessOut } from '../../../core/apiTypes/index.js';

/** What a draft still needs before it can be published. Asked again whenever the agenda changes. */
export default function useReadiness(agenda: Agenda | null, wanted: boolean) {
  const [readiness, setReadiness] = useState<Readiness | null>(null);
  const [error, setError] = useState('');
  const id = agenda?.id;
  const [attempt, setAttempt] = useState(0);
  const retry = useCallback(() => setAttempt((n) => n + 1), []);

  useEffect(() => {
    if (!id || !wanted) { setReadiness(null); return undefined; }
    let current = true;
    api<AgendaReadinessOut>(`/api/agendas/${id}/readiness`).then((found: Readiness) => {
      if (!current) return;
      setReadiness(Array.isArray(found?.problems) ? found : null);
      setError('');
    }, (err: Error) => { if (current) setError(err.message || 'The checklist could not be loaded.'); });
    return () => { current = false; };
  }, [agenda, id, wanted, attempt]);

  return { readiness, error, retry };
}
