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

/** The council members who can move, second and vote. */
export default function useRoster() {
  const [roster, setRoster] = useState<string[]>([]);
  const [rosterErr, setRosterErr] = useState('');
  const loadRoster = useCallback(() => {
    setRosterErr('');
    api('/api/agendas/council-members')
      .then((d) => setRoster(d.members || []))
      .catch((err) => setRosterErr(err.message || 'The council roster could not be loaded.'));
  }, []);
  useEffect(() => { loadRoster(); }, [loadRoster]);
  return { roster, rosterErr, loadRoster };
}
