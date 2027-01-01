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
import type { ApiError } from './http.js';

export interface OpenedByAddress {
  /** There is no such item. */
  missing: boolean;
  /** Why it could not be read. */
  failed: string;
  /** It is still being read. */
  opening: boolean;
  retry: () => void;
}

/**
 * Open the item named in the address once per move, and close it when the address goes back to the list. To open or
 * close one, change the address. An item the user has closed is not reopened by a list refresh.
 * Items missing from the loaded list (filtered out or on a later page) are fetched.
 * Give what it returns to OpenProblem.
 */
export function useDetailFromUrl<T extends { id: number }>({
  id, selectedId, items, ready, onOpen, onClose, fetchOne,
}: {
  /** What the address names, from `useOpenRecord`. */
  id: number | null;
  selectedId?: number | null;
  items: T[];
  ready: boolean;
  onOpen: (item: T) => void;
  onClose: () => void;
  fetchOne: (id: number) => Promise<T>;
}): OpenedByAddress {
  const [problem, setProblem] = useState({ missing: false, failed: '' });
  // The item last dealt with, whether it was opened or not.
  const [settled, setSettled] = useState<number | null>(null);
  const [attempt, setAttempt] = useState(0);
  const handledRef = useRef<number | null>(null);
  const actionsRef = useRef<{
    onOpen: (item: T) => void; onClose: () => void; fetchOne: (id: number) => Promise<T>;
  } | null>(null);

  useEffect(() => {
    actionsRef.current = { onOpen, onClose, fetchOne };
  });

  useEffect(() => {
    const target = id;
    if (target === handledRef.current) return;
    setProblem({ missing: false, failed: '' });
    if (!target) {
      handledRef.current = null;
      setSettled(null);
      actionsRef.current!.onClose();  // the effect above has run first
      return;
    }
    if (selectedId === target) {
      handledRef.current = target;
      setSettled(target);
      return;
    }
    if (!ready) return;
    handledRef.current = target;
    const found = items.find((r) => r.id === target);
    if (found) {
      setSettled(target);
      actionsRef.current!.onOpen(found);
      return;
    }
    actionsRef.current!.fetchOne(target).then(
      (rec) => {
        if (handledRef.current !== target) return;
        setSettled(target);
        actionsRef.current!.onOpen(rec);
      },
      (err: Partial<ApiError> | undefined) => { // whatever was thrown
        if (handledRef.current !== target) return;
        setSettled(target);
        setProblem(err?.status === 404 ? { missing: true, failed: '' } : { missing: false, failed: err?.message || 'the city did not answer' });
      },
    );
  }, [id, items, ready, selectedId, attempt]);

  const wanted = id;
  const retry = () => {
    handledRef.current = null;
    setSettled(null);
    setAttempt((n) => n + 1);
  };
  return { ...problem, opening: wanted !== null && settled !== wanted, retry };
}
