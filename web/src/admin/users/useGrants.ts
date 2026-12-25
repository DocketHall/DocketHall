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

import { useState } from 'react';
import { api } from '../../core/api.js';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { useToast } from '../../core/toast.jsx';
import { guardNavigation, useUnsavedChanges } from '../../core/unsavedChanges.js';
import { CUSTOM } from './constants.js';
import type { DirectoryUser, Position } from './types.js';

const samePermissions = (a: string[], b: string[]) => a.length === b.length && a.every((key) => b.includes(key));

/** The draft behind the Module Grants dialog; `grantsUser` is the account being edited. */
export function useGrants({ positions, loadUsers }: { positions: Position[]; loadUsers: () => Promise<void> }) {
  const [grantsRole, setGrantsRole] = useState('');
  const [grantsPosition, setGrantsPosition] = useState(CUSTOM);
  const [grantsUser, setGrantsUser] = useState<DirectoryUser | null>(null);
  const [grantsDraft, setGrantsDraft] = useState<string[]>([]);
  const [savingGrants, setSavingGrants] = useState(false);
  const [grantsError, setGrantsError] = useState<unknown>(null);
  const showToast = useToast();

  const savedPerms = Array.isArray(grantsUser?.permissions) ? grantsUser.permissions : [];
  // Boolean(grantsUser) is checked first.
  const edited = Boolean(grantsUser) && (grantsRole !== (grantsUser as DirectoryUser).role || !samePermissions(grantsDraft, savedPerms));
  useUnsavedChanges(edited, { discard: () => setGrantsUser(null) });

  // The address keeps a half-filled Add User form out of the question.
  const closeGrants = () => {
    if (!savingGrants) guardNavigation(() => setGrantsUser(null), { to: '/app/users' });
  };

  const openGrantsModal = (u: DirectoryUser) => {
    setGrantsError(null);
    setGrantsUser(u);
    setGrantsRole(u.role);
    setGrantsPosition(CUSTOM);
    setGrantsDraft(Array.isArray(u.permissions) ? [...u.permissions] : []);
  };

  const chooseGrantsPosition = async (key: string) => {
    const chosen = positions.find(p => p.key === key);
    // Boxes ticked by hand would be replaced without a word.
    if (grantsPosition === CUSTOM && edited && !(await confirmAction({
      title: 'Replace the permissions you chose?',
      message: `You have changed permissions for ${(grantsUser as DirectoryUser /* edited is true */).username} by hand. Choosing ${chosen?.label || 'this position'} replaces them with the ones that position comes with. Nothing is saved until you choose Save Grants.`,
      confirmLabel: 'Replace Permissions',
      cancelLabel: 'Keep My Changes',
      danger: true,
    }))) return;
    setGrantsPosition(key);
    // A position is chosen in the dialog, which is open for an account.
    const account = grantsUser as DirectoryUser;
    setGrantsRole(chosen ? chosen.role : account.role);
    setGrantsDraft(chosen ? chosen.permissions : [...(account.permissions || [])]);
  };

  const toggleDraftPerm = (key: string) => {
    setGrantsPosition(CUSTOM);
    setGrantsDraft(prev => (prev.includes(key) ? prev.filter(p => p !== key) : [...prev, key]));
  };

  const handleSaveGrants = async () => {
    if (!grantsUser) return;
    setSavingGrants(true);
    setGrantsError(null);
    try {
      await api(`/api/users/${grantsUser.id}`, {
        method: 'PATCH',
        body: JSON.stringify({
          permissions: grantsDraft,
          ...(grantsRole !== grantsUser.role ? { role: grantsRole } : {}),
        }),
      });
      setGrantsUser(null);
      await loadUsers();
      showToast('Access updated.', 'success');
    } catch (error) {
      setGrantsError(error);
    } finally {
      setSavingGrants(false);
    }
  };

  return {
    grantsUser, closeGrants, grantsRole, grantsPosition, setGrantsPosition, grantsDraft,
    setGrantsDraft, savingGrants, grantsError, openGrantsModal, chooseGrantsPosition,
    toggleDraftPerm, handleSaveGrants,
  };
}

export type Grants = ReturnType<typeof useGrants>;
