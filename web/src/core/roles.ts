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

import type { UserPayload } from './types.js';

export const ROLE_LABELS: Record<string, string> = {
  admin: 'Admin',
  council_member: 'Council Member',
  admin_staff: 'Administrative Staff',
  non_admin_staff: 'Non-Administrative Staff',
  applicant: 'Applicant / Citizen',
  read_only: 'Read-Only',
};

export type Holder = Pick<UserPayload, 'permissions'> | null | undefined;

/** An administrator: only that role holds `*`, and nobody can be given it. */
export const isAdministrator = (user: Holder) => {
  const held = user?.permissions || [];
  return held.includes('*');
};

/**
 * Check whether a user holds a specific permission (or wildcard `*`).
 */
export function hasPermission(user: Holder, perm: string | string[]): boolean {
  if (!user) return false;
  const perms = user.permissions || [];
  if (isAdministrator(user)) return true;
  return Array.isArray(perm) ? perm.some((p) => perms.includes(p)) : perms.includes(perm);
}
