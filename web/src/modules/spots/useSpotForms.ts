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

import { useRef, useState } from 'react';
import { loadKnownContact, saveKnownContact, useLateContact } from '../../core/contactPrefill.js';
import { NOT_SENT, useAppForm } from '../../core/form.js';
import { refresh } from '../../core/loaded.js';
import { holdSpots, sendOrderDetails } from './spotReservationApi.js';
import type { AppForm } from '../../core/form.js';
import type { PickedSpot, PublicSpotOrder, ShownSpotOrder, SpotBuyer, SpotDraft } from './types.js';

// The two forms of a reservation. Both are kept by the page, so that what was typed outlasts a hold.

export type HoldAppForm = AppForm<SpotBuyer>;
export type DetailsAppForm = AppForm<SpotDraft>;

/** Who the spots are held for. */
export function useHoldForm({ me, periodId, picked, onSending, onHeld }: {
  me: Parameters<typeof loadKnownContact>[0];
  periodId: string;
  picked: Map<number, PickedSpot>;
  onSending: () => void;
  onHeld: (order: PublicSpotOrder) => void;
}): HoldAppForm {
  const [known] = useState<SpotBuyer>(() => {
    const { name, email, phone } = loadKnownContact(me);
    return { name, email, phone };
  });
  const form = useAppForm({
    values: known,
    guarded: picked.size > 0, // the form is not on screen without a spot
    send: async (buyer) => {
      onSending();
      try {
        return await holdSpots({ ...buyer, period_id: Number(periodId), spot_ids: [...picked.keys()] });
      } catch (err) {
        void refresh('/api/calendar/spots/public/periods');
        throw err;
      }
    },
    done: (order, buyer) => {
      saveKnownContact(buyer);
      onHeld(order);
    },
  });
  useLateContact(me, ({ name, email, phone }) => form.prefill({ name, email, phone }));
  return form;
}

export const EMPTY_DRAFT: SpotDraft = { answers: {}, address: '', waiver_accepted: false, file: null };

/** What the city asks before it takes payment. A new `attempt` starts with `values`. */
export function useDetailsForm({ order, attempt, values, shown, hasRunOut, onSaved }: {
  order: ShownSpotOrder | null;
  attempt: number;
  values: SpotDraft;
  shown: boolean;
  hasRunOut: (err: unknown) => Promise<boolean>;
  onSaved: (order: PublicSpotOrder) => void;
}): DetailsAppForm {
  const sentFile = useRef<{ number: string; file: File | null }>({ number: '', file: null });
  return useAppForm({
    values,
    record: attempt,
    guarded: shown,
    send: async ({ answers, file, ...rest }) => {
      const { order_number: number, bookings } = order!; // the form is on screen only with an order
      const body = new FormData();
      body.append('payload', JSON.stringify({ ...rest, answers: Object.fromEntries(bookings.map((b) => [b.id, answers[b.spot_id] || {}])) }));
      const alreadySent = sentFile.current.number === number && sentFile.current.file === file;
      if (file && !alreadySent) body.append('file', file);
      try {
        const saved = await sendOrderDetails(number, body);
        sentFile.current = { number, file };
        return saved;
      } catch (err) {
        if (await hasRunOut(err)) return NOT_SENT;
        throw err;
      }
    },
    done: onSaved,
  });
}
