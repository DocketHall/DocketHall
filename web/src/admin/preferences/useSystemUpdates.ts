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
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { api } from '../../core/api.js';
import { refresh } from '../../core/loaded.js';
import { useApi } from '../../core/useApi.js';
import type { SystemUpdateInfoOut } from '../../core/apiTypes/index.js';

/** The installed release, what GitHub has, and the one-click upgrade. */
export function useSystemUpdates() {
  const updates = useApi<SystemUpdateInfoOut>('/api/system/updates');
  const state = updates.data?.upgrade_status?.state;
  // The same answer again, asked for every few seconds until the upgrade is done.
  useApi<SystemUpdateInfoOut>('/api/system/updates', { every: state === 'queued' || state === 'running' ? 3000 : undefined });
  const [triggering, setTriggering] = useState(false);
  const [upgradeErr, setUpgradeErr] = useState('');

  const loadUpdates = () => {
    setUpgradeErr('');
    return updates.reload();
  };

  const startUpgrade = async () => {
    if (!(await confirmAction({ title: 'Install the latest release and restart the site?', message: 'The site is away for a short time while it restarts. Your database and uploaded files will be preserved.', confirmLabel: 'Update and Restart' }))) {
      return;
    }
    setTriggering(true);
    setUpgradeErr('');
    try {
      await api('/api/system/upgrade', { method: 'POST' });
      await refresh('/api/system/updates');
    } catch (e) {
      setUpgradeErr((e as Error).message);
    } finally {
      setTriggering(false);
    }
  };

  return { info: updates.data, loading: updates.asking, triggering, err: upgradeErr || updates.error, state, loadUpdates, startUpgrade };
}
