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
import { publicFetch } from '../../core/publicFetch.js';
import { periodToShow } from './periodToShow.js';
import { PERIODS_URL, isUnpaid, layoutUrl, orderUrl, readStored, store } from './spotReservationApi.js';
import type { Dispatch, SetStateAction } from 'react';
import type { PickedSpot, PublicSpotMap, PublicSpotOrder, PublicSpotPeriod } from './types.js';

/** What is on sale, and which season or show and map are chosen. */
export function useSpotPeriods(linkName: string) {
  const [periods, setPeriods] = useState<PublicSpotPeriod[] | null>(null); // null until read
  const [periodsError, setPeriodsError] = useState('');
  const [periodId, setPeriodId] = useState('');
  const [mapId, setMapId] = useState('');

  const loadPeriods = useCallback(() => {
    setPeriodsError('');
    publicFetch(PERIODS_URL)
      .then((d) => {
        const list: PublicSpotPeriod[] = (d?.periods || []).filter((p: PublicSpotPeriod) => !linkName || p.link_name === linkName);
        setPeriods(list);
        const first = periodToShow(list);
        if (first) {
          setPeriodId(String(first.id));
          setMapId(String(first.maps[0].id));
        }
      })
      .catch((err) => setPeriodsError(err.message));
  }, [linkName]);

  return { periods, periodsError, periodId, setPeriodId, mapId, setMapId, loadPeriods };
}

/** On opening, and after each payment check, reads what is on sale and takes up a reservation left unfinished. */
export function useStoredOrder({ paymentChecks, loadPeriods, showOrder, dropOrder, setProblem, setNotice }: {
  paymentChecks: number;
  loadPeriods: () => void;
  showOrder: (order: PublicSpotOrder) => void;
  /** Take the order off the screen, when nothing about it is left to do. */
  dropOrder: () => void;
  setProblem: (problem: string) => void;
  setNotice: (notice: string) => void;
}) {
  useEffect(() => {
    loadPeriods();
    const number = readStored();
    // An answer that was asked for before the payment was checked must not bring the Pay button back.
    let outdated = false;
    if (number) {
      publicFetch(orderUrl(number))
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
  }, [paymentChecks, loadPeriods, showOrder, dropOrder, setProblem, setNotice]);
}

/** The chosen map with what is open on it now. */
export function useSpotLayout(periodId: string, mapId: string, setPicked: Dispatch<SetStateAction<Map<number, PickedSpot>>>) {
  const [layout, setLayout] = useState<PublicSpotMap | null>(null);
  const [layoutError, setLayoutError] = useState('');
  const layoutSeq = useRef(0);

  const loadLayout = useCallback(() => {
    if (!periodId || !mapId) return;
    const mine = ++layoutSeq.current;
    setLayoutError('');
    publicFetch(layoutUrl(periodId, mapId))
      .then((found: PublicSpotMap) => {
        if (mine !== layoutSeq.current) return;
        setLayout(found);
        // A spot that somebody else took cannot stay selected.
        const gone = new Set(found.groups.flatMap((g) => g.spots).filter((s) => s.state !== 'open').map((s) => s.id));
        setPicked((prev) => ([...prev.keys()].some((id) => gone.has(id)) ? new Map([...prev].filter(([id]) => !gone.has(id))) : prev));
      })
      .catch((err) => { if (mine === layoutSeq.current) setLayoutError(err.message); });
  }, [periodId, mapId, setPicked]);

  useEffect(() => { setLayout(null); loadLayout(); }, [loadLayout]);

  return { layout, layoutError, loadLayout };
}
