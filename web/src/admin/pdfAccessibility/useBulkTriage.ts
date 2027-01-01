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
import { refresh } from '../../core/loaded.js';
import { TRIAGE_LABELS } from './constants.js';
import { keyOf, putTriage } from './triage.js';
import type { AuditItem } from './types.js';

/** The files that are ticked in the list, and sorting them together. */
export function useBulkTriage(auditItems: AuditItem[]) {
  const [chosen, setChosen] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState('');
  // A choice in a row that nobody saved is forgotten when several files are set together, also in a row that did not change.
  const [rounds, setRounds] = useState(0);
  // A file that is no longer listed, or was made exempt, is not changed unseen
  const selectable = auditItems.filter((it) => it.triage_status !== 'archived_exempt');
  const selected = chosen.filter((key) => selectable.some((it) => keyOf(it) === key));

  function toggle(item: AuditItem) {
    const key = keyOf(item);
    setResult('');
    setChosen((keys) => (keys.includes(key) ? keys.filter((k) => k !== key) : [...keys, key]));
  }

  async function sort(nextStatus: string) {
    const items = selectable.filter((it) => selected.includes(keyOf(it)));
    const failed: AuditItem[] = [];
    let reason = '';
    setBusy(true);
    for (const item of items) {
      try {
        await putTriage(item, { triage_status: nextStatus, exempt_reason: '' });
      } catch (err) {
        failed.push(item);
        reason = (err as Error).message;
      }
    }
    setChosen(failed.map(keyOf));
    setResult(
      `${items.length - failed.length} set to ${TRIAGE_LABELS[nextStatus]}.`
      + (failed.length ? ` ${failed.length} not changed: ${failed.map((it) => it.title).join(', ')}. ${reason}` : ''),
    );
    setBusy(false);
    await refresh('/api/pdf/audit');
    setRounds((n) => n + 1);
  }

  return { selected, toggle, busy, result, rounds, sort };
}

export type BulkSorting = ReturnType<typeof useBulkTriage>;
