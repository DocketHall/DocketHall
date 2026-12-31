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

import type { PermissionOut, StaffAccountOut, StaffPositionOut } from '../../core/apiTypes/index.js';

/** An account as `/api/users` sends it (api/app/users.py). */
export type DirectoryUser = StaffAccountOut;

/** One entry of the permissions catalog (`all_permissions_catalog`). */
export type CatalogPermission = PermissionOut;

export interface PermissionGroup {
  id: string;
  title: string;
  items: CatalogPermission[];
}

export type Position = StaffPositionOut;

export type TypePermissions = Record<string, string[]>;

export interface TemporaryPassword {
  username: string;
  password: string;
  /** For a new account: where the invitation went, or "" when none was sent. */
  invitedAt?: string;
}
