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

import { useEffect, useMemo, useState } from 'react';
import { refresh } from '../../core/loaded.js';
import { usePublicApi } from '../../core/usePublicApi.js';
import { canPick } from './spotState.js';
import { periodToShow } from './periodToShow.js';
import { useSetQuery } from '../../core/address.js';
import { findOrder, isUnpaid, readStored, store } from './spotReservationApi.js';
import type { Dispatch, SetStateAction } from 'react';
import type { PickedSpot, PublicSpotOrder, PublicSpotPeriod } from './types.js';
import type { PublicSpotMapOut, SpotPeriodsOut } from '../../core/apiTypes/index.js';

/** What is on sale, and which season or show and map are chosen. */
export function useSpotPeriods(linkName: string) {
  const { data, error, reload } = usePublicApi<SpotPeriodsOut>('/api/calendar/spots/public');
  const periods = useMemo<PublicSpotPeriod[] | null>( // null until read
    () => data?.periods.filter((p) => !linkName || p.link_name === linkName) ?? null, [data, linkName],
  );
  const [chosenPeriod, setPeriodId] = useState('');
  const [chosenMap, setMapId] = useState('');
  const first = periods && periodToShow(periods);
  const periodId = chosenPeriod || String(first?.id ?? '');
  const mapId = chosenMap || String(first?.maps[0].id ?? '');
  return { periods, periodsError: error, periodId, setPeriodId, mapId, setMapId, loadPeriods: reload };
}

/**
 * On opening, and after each payment check, takes up a reservation left unfinished. The order is not kept with what the
 * pages have loaded: it says how many seconds are left, which counts from the moment it arrives.
 */
export function useStoredOrder({ paymentChecks, showOrder, dropOrder, setProblem, setNotice }: {
  paymentChecks: number;
  showOrder: (order: PublicSpotOrder) => void;
  /** Take the order off the screen, when nothing about it is left to do. */
  dropOrder: () => void;
  setProblem: (problem: string) => void;
  setNotice: (notice: string) => void;
}) {
  const setQuery = useSetQuery();
  useEffect(() => {
    if (paymentChecks) void refresh('/api/calendar/spots/public');
    // A link in an email or in My Account names an unpaid reservation.
    const linked = new URLSearchParams(window.location.search).get('order');
    if (linked) {
      store(linked);
      setQuery({ order: '' });
    }
    const number = readStored();
    // An answer that was asked for before the payment was checked must not bring the Pay button back.
    let outdated = false;
    if (number) {
      findOrder(number)
        .then((o) => {
          if (outdated) return;
          if (isUnpaid(o)) showOrder(o);
          else {
            store('');
            dropOrder();
            if (o.status === 'confirmed') setNotice(`Your reservation ${o.order_number} is confirmed.`);
          }
        })
        .catch((err) => {
          if (outdated) return;
          if (err.status === 404) store('');
          else setProblem(`Your reservation could not be looked up: ${err.message}`);
        });
    }
    return () => { outdated = true; };
  }, [paymentChecks, showOrder, dropOrder, setProblem, setNotice, setQuery]);
}

/** The chosen map with what is open on it now. */
export function useSpotLayout(
  periodId: string, mapId: string, picked: Map<number, PickedSpot>, setPicked: Dispatch<SetStateAction<Map<number, PickedSpot>>>,
) {
  const { data, error, asking, reload } = usePublicApi<PublicSpotMapOut>(
    periodId && mapId ? `/api/calendar/spots/public/periods/${periodId}/maps/${mapId}` : null,
  );
  // A spot that somebody else took cannot stay selected. While the map is asked for again it does not know yet.
  if (data && !asking && !error) {
    const gone = data.groups.flatMap((g) => g.spots).filter((s) => !canPick(s) && picked.has(s.id)).map((s) => s.id);
    if (gone.length) setPicked(new Map([...picked].filter(([id]) => !gone.includes(id))));
  }
  return { layout: data ?? null, layoutError: error, loadLayout: reload };
}
