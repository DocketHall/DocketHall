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

import { listOf } from '../../../core/loaded.js';
import { useApi } from '../../../core/useApi.js';
import type { CouncilRosterOut } from '../../../core/apiTypes/index.js';

/** The council members who can move, second and vote. */
export default function useRoster(body = '') {
  const { data, error, reload } = useApi<CouncilRosterOut>(
    `/api/agendas/council-members?body=${encodeURIComponent(body)}`, { fallback: 'The council roster could not be loaded.' },
  );
  return {
    roster: listOf(data?.members),
    // Whether these are the body's own seats, so that there cannot be more votes than names.
    seated: Boolean(data?.seated),
    rosterErr: error, loadRoster: reload,
  };
}
