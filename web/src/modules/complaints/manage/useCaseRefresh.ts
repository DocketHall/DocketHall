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

import { useEffect } from 'react';
import type { RefObject } from 'react';
import type { Complaint } from '../types.js';

/** Keep the open case and the queue current. */
export function useCaseRefresh({ items, applyCase, loadAll, selectedIdRef }: {
  items: Complaint[];
  applyCase: (updated: Complaint) => void;
  loadAll: () => void;
  selectedIdRef: RefObject<number | null>;
}) {
  useEffect(() => {
    const fresh = items.find((r) => r.id === selectedIdRef.current);
    if (fresh) applyCase(fresh);
  }, [items, applyCase, selectedIdRef]);

  useEffect(() => {
    const onAiAction = () => loadAll();
    window.addEventListener('dockethall:ai-action', onAiAction);
    return () => window.removeEventListener('dockethall:ai-action', onAiAction);
  }, [loadAll]);
}
