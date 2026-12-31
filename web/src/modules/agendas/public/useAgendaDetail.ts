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

import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../../../core/api.js';
import { scrollBehavior } from '../../../core/a11y.js';
import type { PublicAgenda } from '../types.js';
import type { PublicAgendaOut } from '../../../core/apiTypes/index.js';

/** The meeting whose items and comments are open; follows the address. */
export function useAgendaDetail(initialItemId: string | number | null | undefined, onOpen: () => void) {
  const [selectedAgendaId, setSelectedAgendaId] = useState<number | null>(null);
  const [agendaDetail, setAgendaDetail] = useState<PublicAgenda | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailErr, setDetailErr] = useState('');
  const [missing, setMissing] = useState(false);
  const detailRequestRef = useRef(0);

  const openAgendaDetail = useCallback(async (agendaId: number) => {
    const request = ++detailRequestRef.current;
    setSelectedAgendaId(agendaId);
    setAgendaDetail(null);
    setDetailLoading(true);
    setDetailErr('');
    setMissing(false);
    onOpen();
    window.scrollTo?.({ top: 0, behavior: scrollBehavior() });
    try {
      const d = await api<PublicAgendaOut>(`/api/agendas/public/${agendaId}`);
      if (request === detailRequestRef.current) setAgendaDetail(d);
    } catch (e) {
      // What a failed request or upload throws is an Error.
      if (request !== detailRequestRef.current) return;
      if ((e as { status?: number }).status === 404) {
        setMissing(true);
        setSelectedAgendaId(null);
      } else setDetailErr((e as Error).message || 'Unable to load agenda items and comments.');
    } finally {
      if (request === detailRequestRef.current) setDetailLoading(false);
    }
  }, [onOpen]);

  const prevInitialIdRef = useRef(initialItemId);
  useEffect(() => {
    const idNum = initialItemId ? Number(initialItemId) : null;
    if (idNum) {
      void openAgendaDetail(idNum);
    } else {
      setMissing(Boolean(initialItemId)); // an address that is no number
      if (prevInitialIdRef.current) setSelectedAgendaId(null);
    }
    prevInitialIdRef.current = initialItemId;
  }, [initialItemId, openAgendaDetail]);

  return { selectedAgendaId, setSelectedAgendaId, agendaDetail, setAgendaDetail, detailLoading, detailErr, missing, openAgendaDetail };
}
