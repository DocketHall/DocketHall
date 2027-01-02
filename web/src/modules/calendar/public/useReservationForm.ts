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
import { publicFetch } from '../../../core/publicFetch.js';
import { formatDateOnly } from '../../../core/api.js';
import { loadKnownContact, useLateContact, saveKnownContact } from '../../../core/contactPrefill.js';
import { NOT_SENT, useAppForm } from '../../../core/form.js';
import { receiptNote } from '../../../core/receiptNote.js';
import type { AppForm } from '../../../core/form.js';
import type { CreatedReservationOut } from '../../../core/apiTypes/index.js';

/** What is typed. The facility and the date are not here: the calendar beside the form picks them too. */
export interface ReservationDraft {
  rental_mode: string;
  start_time: string;
  end_time: string;
  event_title: string;
  notes: string;
  requester_name: string;
  requester_email: string;
  requester_phone: string;
  /** The agreement that was accepted, word for word. Another facility has other words, so they must be accepted again. */
  agreement: string;
}

export type ReservationAppForm = AppForm<ReservationDraft>;

export type Me = Parameters<typeof loadKnownContact>[0];

const contactOf = ({ name, email, phone }: ReturnType<typeof loadKnownContact>) => (
  { requester_name: name, requester_email: email, requester_phone: phone }
);

function sentText(res: CreatedReservationOut, email: string, paymentsEnabled: boolean) {
  if (res.needs_email_confirmation) {
    return `Request ${res.reservation_number} is not finished yet. We sent an email to ${email.trim()}. Open the link in it within 24 hours to send your request to staff. The date is not held for you until then.`;
  }
  return `Request ${res.reservation_number} submitted for ${res.facility_name} on ${formatDateOnly(res.event_date)}. Staff will confirm shortly.${
    paymentsEnabled && res.total_cents > 0 ? ' Once it is approved, look it up below by its number to pay online.' : ''
  } ${receiptNote(res.receipt_held_back, email)}`.trim();
}

/** A request for one facility on one day. `placeOf` answers null when those hours are taken. */
export function useReservationForm({ me, placeOf, paymentsEnabled, onSent }: {
  me?: Me;
  placeOf: (values: ReservationDraft) => { facility_id: number; event_date: string; hourly: boolean } | null;
  paymentsEnabled: boolean;
  onSent: (number: string) => void;
}) {
  const [blank] = useState<ReservationDraft>(() => ({
    rental_mode: 'full_day', start_time: '09:00', end_time: '11:00', event_title: '', notes: '', agreement: '', ...contactOf(loadKnownContact(me)),
  }));
  const [sent, setSent] = useState<{ number: string; text: string } | null>(null);
  const form = useAppForm({
    values: blank,
    blankAfter: (values) => ({ ...values, event_title: '', notes: '', agreement: '' }),
    send: async (values) => {
      const place = placeOf(values);
      if (!place) return NOT_SENT;
      setSent(null);
      const { hourly, ...where } = place;
      return publicFetch<CreatedReservationOut>('/api/calendar/reservations/public', {
        body: {
          ...where,
          rental_mode: hourly ? 'hourly' : 'full_day',
          start_time: hourly ? values.start_time : '',
          end_time: hourly ? values.end_time : '',
          event_title: values.event_title.trim(),
          requester_name: values.requester_name.trim(),
          requester_email: values.requester_email.trim(),
          requester_phone: values.requester_phone.trim(),
          notes: values.notes.trim(),
          agreement: values.agreement,
        },
        fallback: 'Reservation request failed',
      });
    },
    done: (res, values) => {
      saveKnownContact({ name: values.requester_name, email: values.requester_email, phone: values.requester_phone });
      setSent({ number: res.reservation_number, text: sentText(res, values.requester_email, paymentsEnabled) });
      onSent(res.reservation_number || '');
    },
  });
  useLateContact(me, (known) => form.prefill(contactOf(known)));
  return { form, sent };
}
