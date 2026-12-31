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

import { listOf } from '../../core/loaded.js';
import { useApi } from '../../core/useApi.js';
import { DEFAULT_POLICY } from './policy.js';
import type { BackupPolicy } from './types.js';
import type { BackupPolicyPageOut, SavedBackupPolicyOut } from '../../core/apiTypes/index.js';

/** The saved offsite and retention settings. */
export function useBackupPolicy({ hidden = false } = {}) {
  const page = useApi<BackupPolicyPageOut>(hidden ? null : '/api/backup/policy', { fallback: 'Request failed.' });
  const policy: BackupPolicy = { ...DEFAULT_POLICY, ...page.data?.policy };
  return {
    policy,
    snapshots: listOf(page.data?.snapshots),
    loaded: Boolean(page.data),
    error: page.data ? '' : page.error,
    reload: page.reload,
    putSaved: (answer: SavedBackupPolicyOut) => page.change((now) => ({ ...now, policy: answer.policy })),
  };
}
