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
import { useApi } from '../../../core/useApi.js';
import { scrollBehavior } from '../../../core/a11y.js';
import type { ApiError } from '../../../core/api.js';
import type { PublicAgendaOut } from '../../../core/apiTypes/index.js';

/** The meeting whose items and comments are open; follows the address. */
export function useAgendaDetail(initialItemId: string | number | null | undefined, onOpen: () => void) {
  const [selectedAgendaId, setSelectedAgendaId] = useState<number | null>(null);
  const [missing, setMissing] = useState(false);
  const { data, loading, error, failure, reload, change } = useApi<PublicAgendaOut>(
    selectedAgendaId ? `/api/agendas/public/${selectedAgendaId}` : null, { fallback: 'Unable to load agenda items and comments.' },
  );
  if (selectedAgendaId && (failure as ApiError | null)?.status === 404) {
    setMissing(true);
    setSelectedAgendaId(null);
  }

  const openAgendaDetail = useCallback((agendaId: number) => {
    setSelectedAgendaId(agendaId);
    setMissing(false);
    onOpen();
    window.scrollTo?.({ top: 0, behavior: scrollBehavior() });
  }, [onOpen]);

  const prevInitialIdRef = useRef(initialItemId);
  useEffect(() => {
    const idNum = initialItemId ? Number(initialItemId) : null;
    if (idNum) {
      openAgendaDetail(idNum);
    } else {
      setMissing(Boolean(initialItemId)); // an address that is no number
      if (prevInitialIdRef.current) setSelectedAgendaId(null);
    }
    prevInitialIdRef.current = initialItemId;
  }, [initialItemId, openAgendaDetail]);

  return { selectedAgendaId, setSelectedAgendaId, agendaDetail: data, changeDetail: change, detailLoading: loading, detailErr: error, retry: reload, missing, openAgendaDetail };
}
