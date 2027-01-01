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
import { clockTime } from './saleDates.js';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { announce } from '../../core/announce.js';
import { startCheckout } from '../../public/startCheckout.js';
import { HOLD_TOPIC, chooseToPayLater, extendHold, hasEnded, releaseOrder } from './spotReservationApi.js';
import type { PublicSpotOrder, ShownSpotOrder } from './types.js';

// What an action answers when the browser is on its way to another page, so nothing can be pressed twice.
const LEAVING = 'leaving';

/**
 * What the buttons of a held or unpaid reservation do. They are offered only on steps that have an order, which the
 * `!`s rely on.
 */
export function useSpotOrderActions({ order, showOrder, goTo, setError, hasRunOut, onReleased }: {
  order: ShownSpotOrder | null;
  showOrder: (order: PublicSpotOrder) => void;
  goTo: (step: string) => void;
  setError: (error: unknown) => void;
  hasRunOut: (err: unknown) => Promise<boolean>;
  onReleased: () => void;
}) {
  const [busy, setBusy] = useState(false);

  /** Run one request at a time. When the hold turns out to have ended, say so instead of showing the refusal. */
  async function run(action: () => Promise<unknown>) {
    let leaving = false;
    setBusy(true);
    setError(null);
    try {
      leaving = await action() === LEAVING;
    } catch (err) {
      if (!await hasRunOut(err)) setError(err);
    } finally {
      if (!leaving) setBusy(false);
    }
  }

  const release = async () => {
    // A hold runs out by itself within the hour. A reservation to be paid later is the buyer's until they give it up.
    if (order!.status === 'awaiting_payment' && !(await confirmAction({
      title: `Cancel reservation ${order!.order_number}?`,
      message: 'Anyone can then reserve the spots. This cannot be undone.',
      confirmLabel: 'Cancel Reservation', cancelLabel: 'Keep It', danger: true,
    }))) return;
    await run(async () => {
      try {
        await releaseOrder(order!.order_number);
      } catch (err) {
        if (!hasEnded(err as { status?: number })) throw err; // an expired hold is already released
      }
      onReleased();
    });
  };

  const extend = () => run(async () => {
    const o = await extendHold(order!.order_number);
    showOrder(o);
    announce(`Your spots are now held until ${clockTime(Date.now() + o.hold_seconds_left * 1000)}.`, { topic: HOLD_TOPIC });
  });

  const payNow = () => run(async () => {
    await startCheckout('spot_order', order!.id, order!.order_number);
    return LEAVING;
  });

  const payLater = () => run(async () => {
    showOrder(await chooseToPayLater(order!.order_number));
    goTo('');
  });

  return { busy, run, release, extend, payNow, payLater };
}
