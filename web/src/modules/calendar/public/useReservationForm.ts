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

import { useEffect, useState } from 'react';
import { formatDateOnly, formatTime12h } from '../../../core/api.js';
import { loadKnownContact, saveKnownContact } from '../../../core/contactPrefill.js';
import { hasPayableFee } from '../../../core/money.js';
import { rentalPrice } from './rentalPrice.js';
import { contactMissing } from './contactMissing.js';
import { publicJson } from '../../../public/publicJson.js';
import type { FormEvent } from 'react';
import type { useCalendarData } from './useCalendarData.js';
import type { BookedSlot } from '../types.js';
import { receiptNote } from '../../../core/receiptNote.js';

/** Why the chosen hours cannot be asked for, and what still can. */
function takenText(name: string, day: string, slots: BookedSlot[], mode: string, hasHourly: boolean) {
  const whole = slots.some((b) => (b.rental_mode || 'full_day') === 'full_day' || !b.start_time || !b.end_time);
  const date = formatDateOnly(day);
  if (whole && slots.every((b) => b.pending)) {
    return `${name} is held on ${date} for a request that staff have not answered yet. Please choose another date.`;
  }
  if (whole) return `${name} is taken all day on ${date}. Please choose another date.`;
  const hours = slots.map((b) => `${formatTime12h(b.start_time)}–${formatTime12h(b.end_time)}`).join(', ');
  if (mode === 'hourly') return `${name} is taken ${hours} on ${date}. Choose other hours or another date.`;
  if (hasHourly) return `${name} is taken ${hours} on ${date}, so not for the full day. Set Rental Type to Hourly for other hours, or choose another date.`;
  return `${name} is taken for part of ${date}. Please choose another date.`;
}

/** A request for one facility: what was typed, whether the date is taken, and sending it. */
export function useReservationForm({ me, calendar, busy, setBusy, paymentsEnabled, setResLookupNum }: {
  me?: Parameters<typeof loadKnownContact>[0];
  calendar: ReturnType<typeof useCalendarData>;
  busy: boolean;
  setBusy: (busy: boolean) => void;
  paymentsEnabled: boolean;
  setResLookupNum: (number: string) => void;
}) {
  const { data, facId, evDate } = calendar;
  const initialContact = loadKnownContact(me);
  const [rentalMode, setRentalMode] = useState('full_day');
  const [startTime, setStartTime] = useState('09:00');
  const [endTime, setEndTime] = useState('11:00');
  const [evTitle, setEvTitle] = useState('');
  const [reqName, setReqName] = useState(initialContact.name);
  const [reqEmail, setReqEmail] = useState(initialContact.email);
  const [reqPhone, setReqPhone] = useState(initialContact.phone);

  useEffect(() => {
    if (me?.email) setReqEmail((prev) => prev || me.email!.trim()); // checked just before
  }, [me?.email]);
  const [reqNotes, setReqNotes] = useState('');
  const [msg, setMsg] = useState<{ text: string; isError: boolean; error?: unknown; number?: string }>({ text: '', isError: false });

  const selectedFac = (data.facilities || []).find((f) => String(f.id) === String(facId)) || null;
  const hasHourly = Boolean((selectedFac?.hourly_fee || '').trim());
  const effectiveMode = hasHourly ? rentalMode : 'full_day';

  const daySlots = (data.booked_slots || []).filter(
    (b) => evDate && facId && String(b.facility_id) === String(facId) && b.event_date === evDate,
  );
  const dateBooked = Boolean(
    daySlots.some((b) => {
      if ((b.rental_mode || 'full_day') === 'full_day' || effectiveMode === 'full_day') return true;
      if (!startTime || !endTime || !b.start_time || !b.end_time) return false;
      return startTime < b.end_time && endTime > b.start_time;
    }),
  );

  const price = selectedFac ? rentalPrice(selectedFac, effectiveMode, startTime, endTime) : null;

  async function handleReserve(e: FormEvent) {
    e.preventDefault();
    if (busy || dateBooked) return;
    setMsg({ text: '', isError: false });
    if (!reqEmail.trim() && !reqPhone.trim()) {
      const error = contactMissing('requester_email', 'requester_phone');
      setMsg({ text: error.message, isError: true, error });
      return;
    }
    setBusy(true);
    try {
      const res = await publicJson('/api/calendar/reservations/public', {
        method: 'POST',
        body: JSON.stringify({
          facility_id: Number(facId),
          event_date: evDate,
          rental_mode: effectiveMode,
          start_time: effectiveMode === 'hourly' ? startTime : '',
          end_time: effectiveMode === 'hourly' ? endTime : '',
          event_title: evTitle.trim(),
          requester_name: reqName.trim(),
          requester_email: reqEmail.trim(),
          requester_phone: reqPhone.trim(),
          notes: reqNotes.trim(),
        }),
      }, 'Reservation request failed');
      saveKnownContact({ name: reqName, email: reqEmail, phone: reqPhone });
      setMsg({
        text: res.needs_email_confirmation
          ? `Request ${res.reservation_number} is not finished yet. We sent an email to ${reqEmail.trim()}. Open the link in it within 24 hours to send your request to staff. The date is not held for you until then.`
          : `Request ${res.reservation_number} submitted for ${res.facility_name} on ${formatDateOnly(res.event_date)}. Staff will confirm shortly.${
          paymentsEnabled && hasPayableFee(res.fee_amount) ? ' Once it is approved, look it up below by its number to pay online.' : ''
        } ${receiptNote(res.receipt_held_back, reqEmail)}`.trim(),
        isError: false,
        number: res.reservation_number,
      });
      setResLookupNum(res.reservation_number || '');
      setEvTitle('');
      setReqNotes('');
    } catch (err) {
      setMsg({ text: (err as Error).message, isError: true, error: err });
    } finally {
      setBusy(false);
    }
  }

  const takenMessage = dateBooked ? takenText(selectedFac?.name || 'This facility', evDate, daySlots, effectiveMode, hasHourly) : '';

  return {
    price, takenMessage, selectedFac, hasHourly, effectiveMode, setRentalMode, startTime, setStartTime, endTime, setEndTime, evTitle, setEvTitle,
    reqName, setReqName, reqEmail, setReqEmail, reqPhone, setReqPhone, reqNotes, setReqNotes, msg, dateBooked, handleReserve,
  };
}
