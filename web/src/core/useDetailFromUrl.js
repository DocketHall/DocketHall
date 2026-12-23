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

import { useEffect, useRef } from 'react';

/**
 * Open the item named in the URL once per navigation, and close it when the URL goes
 * back to the list. An item the user has closed is not reopened by a list refresh.
 * Items missing from the loaded list (filtered out or on a later page) are fetched.
 */
export function useDetailFromUrl({ initialId, selectedId, items, ready, onOpen, onClose, fetchOne, onError }) {
  const handledRef = useRef(null);
  const actionsRef = useRef(null);

  useEffect(() => {
    actionsRef.current = { onOpen, onClose, fetchOne, onError };
  });

  useEffect(() => {
    const target = Number(initialId) || null;
    if (target === handledRef.current) return;
    if (!target) {
      handledRef.current = null;
      actionsRef.current.onClose();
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
      actionsRef.current.onOpen(found);
      return;
    }
    actionsRef.current.fetchOne(target).then(
      (rec) => { if (handledRef.current === target) actionsRef.current.onOpen(rec); },
      (err) => { if (handledRef.current === target) actionsRef.current.onError(err); },
    );
  }, [initialId, items, ready, selectedId]);
}
