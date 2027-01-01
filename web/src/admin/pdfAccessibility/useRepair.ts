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
import type { ApiError } from '../../core/api.js';
import { api } from '../../core/api.js';
import { refresh } from '../../core/loaded.js';
import { useToast } from '../../core/toast.jsx';
import { keyOf } from './triage.js';
import type { AuditItem, RepairReport } from './types.js';
import type { RepairedPdfOut } from '../../core/apiTypes/index.js';

/** Fixing a stored file's title and text layer. */
export function useRepair() {
  const showToast = useToast();
  const [busyKey, setBusyKey] = useState('');
  const [result, setResult] = useState<RepairReport | null>(null);

  async function repair(item: AuditItem) {
    setBusyKey(keyOf(item));
    setResult(null);
    try {
      const res = await api<RepairedPdfOut>('/api/pdf/audit/remediate', {
        method: 'POST',
        body: JSON.stringify({
          source_type: item.source_type, source_id: item.source_id, title: item.title, run_ocr: true,
        }),
      });
      setResult({ ...res, title: item.title });
      await refresh('/api/pdf/audit');
    } catch (err) {
      showToast((err as Error).message || 'The file could not be fixed', 'error');
      if ((err as ApiError).status === 409) await refresh('/api/pdf/audit'); // something changed since the list was loaded
    } finally {
      setBusyKey('');
    }
  }

  return { busyKey, result, setResult, repair };
}

export type Repairs = ReturnType<typeof useRepair>;
