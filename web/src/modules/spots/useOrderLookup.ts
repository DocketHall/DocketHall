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

import { useCallback, useEffect, useRef } from 'react';
import { announce } from '../../core/announce.js';
import { refresh } from '../../core/loaded.js';
import { findOrder, hasEnded, isUnpaid, store } from './spotReservationApi.js';
import type { PublicSpotOrder, ShownSpotOrder } from './types.js';

const RAN_OUT = 'Your time ran out, so your spots went back on sale. What you typed is kept. Any of the spots that are still free are selected below: hold them again to go on.';

/** Where a reservation stands on the server, and leaving it. */
export function useOrderLookup({ order, showOrder, dropOrder, goTo, setProblem, setLinkNote, onConfirmed, onRanOut }: {
  order: ShownSpotOrder | null;
  showOrder: (order: PublicSpotOrder) => void;
  dropOrder: () => void;
  goTo: (step: string) => void;
  setProblem: (problem: string) => void;
  setLinkNote: (note: string) => void;
  onConfirmed: (said: string) => void;
  /** Is given the order on screen, whose spots are on sale again, and what the server says of it now. */
  onRanOut: (held: ShownSpotOrder, now: PublicSpotOrder) => void;
}) {
  /** Back to choosing spots. */
  const leaveOrder = useCallback(() => {
    store('');
    dropOrder();
    goTo('');
    void refresh('/api/calendar/spots/public/periods');
  }, [dropOrder, goTo]);

  /**
   * Look the order up again and show where it stands. Returns false when that could not be learned.
   * `asked` when the buyer says that they opened the emailed link. Offered only with an order, which the `!` relies on.
   */
  const lookAgain = async ({ asked = false }: { asked?: boolean } = {}) => {
    const held = order!;
    let now: PublicSpotOrder;
    try {
      now = await findOrder(held.order_number);
    } catch (err) {
      setProblem(`Your reservation could not be looked up: ${(err as Error).message}`);
      return false;
    }
    setProblem('');
    if (isUnpaid(now)) {
      showOrder(now);
      if (now.status !== held.status) goTo('');
      else if (asked && now.needs_email_confirmation) {
        const note = 'We cannot see yet that the link was opened. Open it in the newest email from us, select Keep My Spots, then try again here. If there is no email, look in your spam folder.';
        setLinkNote(note);
        announce(note);
      }
      return true;
    }
    leaveOrder();
    if (now.status === 'confirmed') {
      const said = `Your reservation ${now.order_number} is confirmed.`;
      onConfirmed(said);
      announce(said);
    } else {
      setProblem(RAN_OUT);
      onRanOut(held, now);
    }
    return true;
  };

  /** Whether a request was refused because the hold has ended. If so, that is shown instead of the refusal. */
  const hasRunOut = async (err: unknown) => {
    if (!order || !hasEnded(err as { status?: number })) return false; // the requests throw ApiError, which has the status
    const now = await findOrder(order.order_number).catch(() => null);
    if (!now || isUnpaid(now)) return false;
    await lookAgain();
    return true;
  };

  return { leaveOrder, lookAgain, hasRunOut };
}

/** The emailed link opens in another tab or app: look again when the buyer comes back to this page. */
export function useLookOnReturn(waiting: boolean, lookAgain: () => unknown) {
  const look = useRef(lookAgain);
  useEffect(() => { look.current = lookAgain; });
  useEffect(() => {
    if (!waiting) return undefined;
    const back = () => { void look.current(); };
    window.addEventListener('focus', back);
    return () => window.removeEventListener('focus', back);
  }, [waiting]);
}
