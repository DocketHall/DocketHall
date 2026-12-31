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

import { hasPermission, isAdministrator } from '../api.js';
import type { UserPayload } from '../types.js';

// The staff whose uploads are checked (each module's `StoredPdfKind` on the server)
const PDF_PERMISSIONS = ['agendas.manage', 'codification.manage', 'complaints.manage', 'notices.manage', 'permits.manage', 'records.manage'];

/** Which of the pages outside the modules this person may open. */
export function menuAccess(me: UserPayload | null) {
  const canManageSettings = hasPermission(me, 'settings.manage');
  return {
    isAdmin: isAdministrator(me),
    canManageSettings,
    canCheckPdfs: canManageSettings || PDF_PERMISSIONS.some((p) => hasPermission(me, p)),
    canVerifyAddresses: hasPermission(me, 'residents.verify'),
    canManageBilling: hasPermission(me, 'billing.manage'),
    canManageBlog: hasPermission(me, 'blog.manage'),
  };
}

export type MenuAccess = ReturnType<typeof menuAccess>;

export const hasAdminMenu = ({ isAdmin, canCheckPdfs, canVerifyAddresses, canManageBilling }: MenuAccess) => (
  isAdmin || canCheckPdfs || canVerifyAddresses || canManageBilling
);
