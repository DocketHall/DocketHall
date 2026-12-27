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

import React, { useEffect, useRef, useState } from 'react';
import BusyButton from '../../core/BusyButton.jsx';
import { announce } from '../../core/announce.js';
import { clockTime } from './saleDates.js';
import { HOLD_TOPIC } from './spotReservationApi.js';
import type { ShownSpotOrder } from './types.js';
import { counted } from '../../core/words.js';

const minutesLeft = (seconds: number) => {
  if (seconds <= 0) return 'No time left';
  if (seconds < 60) return 'Less than a minute left';
  const minutes = Math.round(seconds / 60);
  return `${counted(minutes, 'minute')} left`;
};

/**
 * How long the spots are still held, with a way to ask for more time. It says so before the time runs out.
 * `order.endsAt` is when the hold ends by this device's clock.
 */
export default function HoldClock({ order, busy, onExtend, onRunOut }: { order: ShownSpotOrder; busy: boolean; onExtend: () => void; onRunOut: () => void }) {
  const [now, setNow] = useState(() => Date.now());
  const runOut = useRef(onRunOut);
  useEffect(() => { runOut.current = onRunOut; });

  const { endsAt, can_extend_hold: canExtend } = order;
  useEffect(() => {
    setNow(Date.now());
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [endsAt]);

  const seconds = Math.max(0, Math.ceil((endsAt - now) / 1000));
  // Two minutes ahead, or half the time when a season holds spots for less than four minutes.
  const soon = seconds <= Math.min(120, order.period.hold_minutes * 30);
  const over = seconds === 0;

  useEffect(() => {
    if (!soon || over) return;
    announce(
      `${minutesLeft(Math.ceil((endsAt - Date.now()) / 1000))} before your spots go back on sale.${canExtend ? ' Select Give me more time to keep them.' : ''}`,
      { assertive: true, topic: HOLD_TOPIC },
    );
  }, [soon, over, endsAt, canExtend]);

  // Once the clock is gone, so is the hold: nothing may still say when it ends.
  useEffect(() => () => announce('', { topic: HOLD_TOPIC }), []);

  useEffect(() => { if (over) runOut.current(); }, [over, endsAt]);

  return (
    <div className={`spot-clock${soon ? ' soon' : ''}`}>
      <p>
        Held for you until <strong>{clockTime(endsAt)}</strong>. <strong>{minutesLeft(seconds)}</strong>.
        {!canExtend && ' This is the longest that spots can be held without payment.'}
      </p>
      <BusyButton className="btn sm" busy={busy} unavailable={!canExtend} onClick={onExtend}>Give me more time</BusyButton>
    </div>
  );
}
