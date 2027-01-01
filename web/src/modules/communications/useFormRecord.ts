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
import { scrollBehavior } from '../../core/a11y.js';
import { useOpenRecord } from '../../core/address.js';
import { useDetailFromUrl } from '../../core/useDetailFromUrl.js';

/** For a list that always has every record, so that there is no request for one. */
const notListed = () => Promise.reject(Object.assign(new Error(), { status: 404 }));

interface FormRecordOptions<T> {
  items: T[];
  ready: boolean;
  /** The address without a record, when that is not `base`. */
  closed?: string;
  fetchOne?: (id: number) => Promise<T>;
  /** The address shows something else of the record than its form. */
  elsewhere?: boolean;
}

/** What the form of a screen edits: the record that the address names, or null for a new one. */
export function useFormRecord<T extends { id: number }>(base: string, { items, ready, closed, fetchOne = notListed, elsewhere = false }: FormRecordOptions<T>) {
  const [named, openAddress] = useOpenRecord(base, { closed });
  const id = elsewhere ? null : named;
  // `visit` changes when something else is opened, and not when the form goes on with what it has just added.
  const [{ record, visit }, setShown] = useState<{ record: T | null; visit: number }>({ record: null, visit: 0 });

  const show = (next: T | null) => {
    setShown((now) => ({ record: next, visit: now.visit + 1 }));
    if (next) window.scrollTo({ top: 0, behavior: scrollBehavior() });
  };
  const address = useDetailFromUrl({ id, selectedId: record?.id, items, ready, onOpen: show, onClose: () => show(null), fetchOne });

  return {
    record, visit,
    /** For OpenProblem. What the form goes on with is on screen already. */
    address: { ...address, opening: address.opening && record?.id !== id },
    open: (next: number) => openAddress(next),
    close: () => {
      show(null);
      openAddress(null, { saved: true });
    },
    /** Go on editing this in the form as it is: it was just added, or its file was. */
    keep: (saved: T) => {
      setShown((now) => ({ ...now, record: saved }));
      openAddress(saved.id, { saved: true });
    },
  };
}
