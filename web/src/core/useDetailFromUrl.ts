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

import { useEffect, useRef, useState } from 'react';
import type { JsonAnswer } from './types.js';

/**
 * Open the item named in the URL once per navigation, and close it when the URL goes
 * back to the list. An item the user has closed is not reopened by a list refresh.
 * Items missing from the loaded list (filtered out or on a later page) are fetched.
 * Returns whether there is no such item: show a NotFoundNote then. `onError` hears of every other failure.
 */
export function useDetailFromUrl<T extends { id: number }>({
  initialId, selectedId, items, ready, onOpen, onClose, fetchOne, onError,
}: {
  initialId?: number | string | null;
  selectedId?: number | null;
  items: T[];
  ready: boolean;
  onOpen: (item: T) => void;
  onClose: () => void;
  fetchOne: (id: number) => Promise<T>;
  onError: (err: JsonAnswer) => void;  // whatever was thrown
}) {
  const [missing, setMissing] = useState(false);
  const handledRef = useRef<number | null>(null);
  const actionsRef = useRef<{
    onOpen: (item: T) => void; onClose: () => void; fetchOne: (id: number) => Promise<T>; onError: (err: JsonAnswer) => void;
  } | null>(null);

  useEffect(() => {
    actionsRef.current = { onOpen, onClose, fetchOne, onError };
  });

  useEffect(() => {
    const target = Number(initialId) || null;
    if (target === handledRef.current) return;
    setMissing(false);
    if (!target) {
      handledRef.current = null;
      actionsRef.current!.onClose();  // the effect above has run first
      return;
    }
    if (selectedId === target) {
      handledRef.current = target;
      return;
    }
    if (!ready) return;
    handledRef.current = target;
    const found = items.find((r) => r.id === target);
    if (found) {
      actionsRef.current!.onOpen(found);
      return;
    }
    actionsRef.current!.fetchOne(target).then(
      (rec) => { if (handledRef.current === target) actionsRef.current!.onOpen(rec); },
      (err) => {
        if (handledRef.current !== target) return;
        if (err?.status === 404) setMissing(true);
        else actionsRef.current!.onError(err);
      },
    );
  }, [initialId, items, ready, selectedId]);

  return missing;
}
