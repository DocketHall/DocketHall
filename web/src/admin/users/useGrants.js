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
import { useToast } from '../../core/toast.jsx';
import { CUSTOM } from './constants.js';

/** The draft behind the Module Grants dialog; `grantsUser` is the account being edited. */
export function useGrants({ positions, loadUsers }) {
  const [grantsRole, setGrantsRole] = useState('');
  const [grantsPosition, setGrantsPosition] = useState(CUSTOM);
  const [grantsUser, setGrantsUser] = useState(null);
  const [grantsDraft, setGrantsDraft] = useState([]);
  const [savingGrants, setSavingGrants] = useState(false);
  const [grantsError, setGrantsError] = useState(null);
  const showToast = useToast();

  const openGrantsModal = (u) => {
    setGrantsError(null);
    setGrantsUser(u);
    setGrantsRole(u.role);
    setGrantsPosition(CUSTOM);
    setGrantsDraft(Array.isArray(u.permissions) ? [...u.permissions] : []);
  };

  const chooseGrantsPosition = (key) => {
    setGrantsPosition(key);
    const chosen = positions.find(p => p.key === key);
    setGrantsRole(chosen ? chosen.role : grantsUser.role);
    setGrantsDraft(chosen ? chosen.permissions : [...(grantsUser.permissions || [])]);
  };

  const toggleDraftPerm = (key) => {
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
    grantsUser, setGrantsUser, grantsRole, grantsPosition, setGrantsPosition, grantsDraft,
    setGrantsDraft, savingGrants, grantsError, openGrantsModal, chooseGrantsPosition,
    toggleDraftPerm, handleSaveGrants,
  };
}
