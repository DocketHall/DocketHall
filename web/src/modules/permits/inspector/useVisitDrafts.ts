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

import { useCallback, useRef, useState } from 'react';
import { api } from '../../../core/api.js';
import { readJsonStorage, writeJsonStorage } from './storage.js';
import type { Drafts, InspectionDraft } from './storage.js';
import type { PermitDetailOut } from '../../../core/apiTypes/index.js';

export type UpdateDrafts = (change: (latest: Drafts) => Drafts) => boolean;

/** The visits saved on this device. */
export function useVisitDrafts(draftsKey: string) {
  const [drafts, setDrafts] = useState(() => readJsonStorage<Drafts>(draftsKey, {}));
  const latest = useRef(drafts);
  // Changes always start from the latest drafts, never from the copy a slow request began with.
  const updateDrafts: UpdateDrafts = useCallback((change) => {
    const next = change({ ...latest.current });
    latest.current = next;
    setDrafts(next);
    return writeJsonStorage(draftsKey, next);
  }, [draftsKey]);
  const latestDrafts = useCallback(() => latest.current, []);
  return { drafts, latestDrafts, updateDrafts };
}

export function sendDraft(inspId: string | number, draft: InspectionDraft) {
  const body: Record<string, unknown> = {};
  for (const key of ['checklist', 'result', 'notes', 'signed_by', 'signature_data'] as const) {
    if (draft[key] !== undefined) body[key] = draft[key];
  }
  return api<PermitDetailOut>(`/api/permits/${draft.permit_id}/inspections/${inspId}`, { method: 'PATCH', body: JSON.stringify(body), opened: draft.opened });
}
