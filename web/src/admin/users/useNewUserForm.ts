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

import { useEffect, useState } from 'react';
import { useSubmit } from '../../core/useSubmit.js';
import { api } from '../../core/api.js';
import { useUnsavedChanges } from '../../core/unsavedChanges.js';
import { CUSTOM } from './constants.js';
import type { CatalogPermission, Position, TemporaryPassword, TypePermissions } from './types.js';
import type { NewStaffAccountOut, StaffPositionsOut } from '../../core/apiTypes/index.js';

/**
 * The Add User form, and the positions it and the grants dialog choose from. It lives in the page
 * so that a half-filled form survives a change of tab.
 */
export function useNewUserForm({ permissionsCatalog, loadUsers, onCreated }: {
  permissionsCatalog: CatalogPermission[];
  loadUsers: () => Promise<void>;
  onCreated: (created: TemporaryPassword) => void;
}) {
  const [firstName, setFirstName] = useState('');
  const [lastName, setLastName] = useState('');
  const [email, setEmail] = useState('');
  const [title, setTitle] = useState('');
  const [role, setRole] = useState('council_member');
  const [newPerms, setNewPerms] = useState<string[]>([]);
  const [positions, setPositions] = useState<Position[]>([]);
  const [typePermissions, setTypePermissions] = useState<TypePermissions>({});
  const [position, setPosition] = useState('');
  const [customOpen, setCustomOpen] = useState(false);
  const [err, setErr] = useState<unknown>(null);
  useUnsavedChanges(Boolean(firstName || lastName || email || title || position || newPerms.length), { within: '/app/users' });

  // Modules can be turned on or off while this page is open, which changes what a position grants.
  useEffect(() => {
    api<StaffPositionsOut>('/api/users/positions')
      .then((data) => {
        setPositions(Array.isArray(data?.positions) ? data.positions : []);
        setTypePermissions(data?.type_permissions || {});
      })
      .catch(() => setCustomOpen(true)); // the fields can still be filled in by hand
  }, [permissionsCatalog]);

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
      await loadUsers().catch(() => {}); // the directory says so itself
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
