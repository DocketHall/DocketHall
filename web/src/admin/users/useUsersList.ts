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
import { fetchAllPages } from '../../core/fetchAllPages.js';
import type { DirectoryUser } from './types.js';

/** Every account, reloaded when the AI assistant changes something. */
export function useUsersList() {
  const [users, setUsers] = useState<DirectoryUser[]>([]);
  const [loadError, setLoadError] = useState('');
  const [loaded, setLoaded] = useState(false);

  const loadUsers = useCallback(async () => {
    try {
      const list = await fetchAllPages('/api/users', { firstPageBare: true });
      setUsers(Array.isArray(list) ? list : []);
      setLoadError('');
      setLoaded(true);
    } catch (error) {
      setLoadError((error as Error).message);
      throw error;
    }
  }, []);

  useEffect(() => {
    loadUsers().catch(() => {});
  }, [loadUsers]);

  useEffect(() => {
    const onAiAction = () => loadUsers().catch(() => {}); // a background refresh: what is on screen stays
    window.addEventListener('dockethall:ai-action', onAiAction);
    return () => window.removeEventListener('dockethall:ai-action', onAiAction);
  }, [loadUsers]);

  return { users, loadError, loaded, loadUsers };
}
