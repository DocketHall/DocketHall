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
import type { CouncilRosterOut } from '../../../core/apiTypes/index.js';

/** The council members who can move, second and vote. */
export default function useRoster(body = '') {
  const [roster, setRoster] = useState<string[]>([]);
  const [rosterErr, setRosterErr] = useState('');
  // Whether these are the body's own seats, so that there cannot be more votes than names.
  const [seated, setSeated] = useState(false);
  const loadRoster = useCallback(() => {
    setRosterErr('');
    api<CouncilRosterOut>(`/api/agendas/council-members?body=${encodeURIComponent(body)}`)
      .then((d) => { setRoster(d.members || []); setSeated(Boolean(d.seated)); })
      .catch((err) => setRosterErr(err.message || 'The council roster could not be loaded.'));
  }, [body]);
  useEffect(() => { loadRoster(); }, [loadRoster]);
  return { roster, rosterErr, loadRoster, seated };
}
