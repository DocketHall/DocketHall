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
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { api } from '../../core/api.js';
import type { SystemUpdateInfo } from './types.js';
import type { SystemUpdateInfoOut } from '../../core/apiTypes/index.js';

/** The installed release, what GitHub has, and the one-click upgrade. */
export function useSystemUpdates() {
  const [info, setInfo] = useState<SystemUpdateInfo | null>(null);
  const [loading, setLoading] = useState(false);
  const [triggering, setTriggering] = useState(false);
  const [err, setErr] = useState('');

  const loadUpdates = async () => {
    setLoading(true);
    setErr('');
    try {
      const data = await api<SystemUpdateInfoOut>('/api/system/updates');
      setInfo(data);
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadUpdates();
  }, []);

  const state = info?.upgrade_status?.state;
  useEffect(() => {
    if (state !== 'queued' && state !== 'running') return undefined;
    const t = setInterval(loadUpdates, 3000);
    return () => clearInterval(t);
  }, [state]);

  const startUpgrade = async () => {
    if (!(await confirmAction({ title: 'Install the latest release and restart the site?', message: 'The site is away for a short time while it restarts. Your database and uploaded files will be preserved.', confirmLabel: 'Update and Restart' }))) {
      return;
    }
    setTriggering(true);
    setErr('');
    try {
      await api('/api/system/upgrade', { method: 'POST' });
      await loadUpdates();
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setTriggering(false);
    }
  };

  return { info, loading, triggering, err, state, loadUpdates, startUpgrade };
}
