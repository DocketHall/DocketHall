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
import { api } from '../../../core/api.js';
import { useToast } from '../../../core/toast.jsx';
import type { ContractorPermitOut } from '../../../core/apiTypes/index.js';
import { CONTRACTORS } from './constants.js';

/** The permits filed with one contractor, opened under its row. They are asked for once. */
export function useLinkedPermits() {
  const showToast = useToast();
  const [openId, setOpenId] = useState<number | null>(null);
  const [loaded, setLoaded] = useState<Record<number, ContractorPermitOut[]>>({});
  const toggle = async (id: number) => {
    setOpenId(openId === id ? null : id);
    if (openId === id || loaded[id]) return;
    try {
      const rows = await api<ContractorPermitOut[]>(`${CONTRACTORS}/${id}/permits`);
      setLoaded((all) => ({ ...all, [id]: Array.isArray(rows) ? rows : [] }));
    } catch (err) {
      setOpenId((now) => (now === id ? null : now)); // so pressing again tries again
      showToast((err as Error).message, 'error');
    }
  };
  return { openId, permitsOf: (id: number): ContractorPermitOut[] | undefined => loaded[id], toggle };
}
