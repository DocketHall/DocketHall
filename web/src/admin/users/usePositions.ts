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

import { listOf } from '../../core/loaded.js';
import { useApi } from '../../core/useApi.js';
import type { StaffPositionsOut } from '../../core/apiTypes/index.js';
import type { Position, TypePermissions } from './types.js';

/** The jobs that an account can be given, and what each user type may do without further permissions. */
export function usePositions() {
  const access = useApi<StaffPositionsOut>('/api/users/positions');
  const positions: Position[] = listOf(access.data?.positions);
  const typePermissions: TypePermissions = access.data?.type_permissions ?? {};
  return { positions, typePermissions, failed: Boolean(access.error) };
}
