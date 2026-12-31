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
import { useSubmit } from '../../core/useSubmit.js';
import { api } from '../../core/api.js';
import { listOf, refresh } from '../../core/loaded.js';
import { useUnsavedChanges } from '../../core/unsavedChanges.js';
import { useApi } from '../../core/useApi.js';
import { CUSTOM } from './constants.js';
import type { Position, TemporaryPassword, TypePermissions } from './types.js';
import type { NewStaffAccountOut, StaffPositionsOut } from '../../core/apiTypes/index.js';

/**
 * The Add User form, and the positions it and the grants dialog choose from. It lives in the page
 * so that a half-filled form survives a change of tab.
 */
export function useNewUserForm({ onCreated }: { onCreated: (created: TemporaryPassword) => void }) {
  const [firstName, setFirstName] = useState('');
  const [lastName, setLastName] = useState('');
  const [email, setEmail] = useState('');
  const [title, setTitle] = useState('');
  const [role, setRole] = useState('council_member');
  const [newPerms, setNewPerms] = useState<string[]>([]);
  const access = useApi<StaffPositionsOut>('/api/users/positions');
  const positions: Position[] = listOf(access.data?.positions);
  const typePermissions: TypePermissions = access.data?.type_permissions ?? {};
  const [position, setPosition] = useState('');
  const [customChosen, setCustomOpen] = useState<boolean | null>(null);
  const customOpen = customChosen ?? Boolean(access.error); // without the positions, the fields are filled in by hand
  const [err, setErr] = useState<unknown>(null);
  useUnsavedChanges(Boolean(firstName || lastName || email || title || position || newPerms.length), { within: '/app/users' });

  const choosePosition = (key: string) => {
    setPosition(key);
    const chosen = positions.find(p => p.key === key);
    if (!chosen) {
      setCustomOpen(true);
      return;
    }
    setRole(chosen.role);
    setNewPerms(chosen.permissions);
  };

  const toggleNewPerm = (key: string) => {
    setPosition(CUSTOM);
    setNewPerms(prev => (prev.includes(key) ? prev.filter(p => p !== key) : [...prev, key]));
  };

  const [creating, handleCreate] = useSubmit(async () => {
    setErr(null);
    try {
      const created = await api<NewStaffAccountOut>('/api/users', {
        method: 'POST',
        body: JSON.stringify({
          email: email.trim(),
          first_name: firstName.trim(),
          last_name: lastName.trim(),
          title: title.trim(),
          role,
          permissions: newPerms,
        }),
      });
      setFirstName('');
      setLastName('');
      setEmail('');
      setTitle('');
      setRole('council_member');
      setNewPerms([]);
      setPosition('');
      setCustomOpen(false);
      onCreated({ username: created.username, password: created.generated_password, invitedAt: created.invited ? created.email ?? '' : '' });
      await refresh('/api/users');
    } catch (error) {
      setErr(error);
    }
  });

  return {
    firstName, setFirstName, lastName, setLastName, email, setEmail, title, setTitle,
    role, setRole, newPerms, positions, typePermissions, position, setPosition,
    customOpen, setCustomOpen, err, choosePosition, toggleNewPerm, creating, handleCreate,
  };
}

export type NewUserForm = ReturnType<typeof useNewUserForm>;
