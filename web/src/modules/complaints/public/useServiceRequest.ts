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

import { useEffect, useEffectEvent, useState } from 'react';
import { useAppForm } from '../../../core/form.js';
import { publicFetch } from '../../../core/publicFetch.js';
import { validationError } from '../../../core/http.js';
import { accountContact, useLateContact } from '../../../core/contactPrefill.js';
import { useStatusLookup } from '../../../core/useStatusLookup.js';
import { coordinateErrors } from './coordinates.js';
import { positionOf } from './pinLocation.js';
import type { UserPayload } from '../../../core/types.js';
import type { Thrown } from '../types.js';
import type { WorkOrderOut, WorkOrderStatusOut } from '../../../core/apiTypes/index.js';

const BLANK = {
  category: 'Pothole / Street', location: '', description: '', latitude: '', longitude: '', photo: [] as ArrayLike<File>,
};

/** Who asks. It stays in the form for the next request. */
const reporterOf = (me: UserPayload | null | undefined) => {
  const { name, email } = accountContact(me);
  return { reporter_name: name, reporter_email: email };
};

/** The request is in by now, so a photo that is refused must not look as if nothing was sent. Gives back why it was refused. */
async function sendPhoto(number: string, photo: File) {
  const body = new FormData();
  body.append('work_order_number', number);
  body.append('file', photo);
  try {
    await publicFetch('/api/complaints/work-orders/public/photo', { body, fallback: 'The photo was not accepted.' });
    return '';
  } catch (err) {
    return (err as Thrown).message || '';
  }
}

/**
 * A 311 service request. Kept by the tab, so switching views keeps what was typed.
 * @param within The address of the tab
 * @param onSent Called with the number of the request
 */
export function useServiceRequest(me: UserPayload | null | undefined, within: string, onSent: (number: string) => void) {
  const [blank] = useState(() => ({ ...BLANK, ...reporterOf(me) }));
  const [sent, setSent] = useState<(WorkOrderOut & { photoError: string }) | null>(null);

  const form = useAppForm({
    values: blank,
    blankAfter: ({ reporter_name, reporter_email }) => ({ ...BLANK, reporter_name, reporter_email }),
    within,
    send: async ({ photo: { 0: photo }, ...values }) => {
      setSent(null);
      const wrong = coordinateErrors(values.latitude, values.longitude);
      if (wrong.length) throw validationError(wrong);
      const order = await publicFetch<WorkOrderOut>('/api/complaints/work-orders/public', {
        body: { ...values, ...positionOf(values) },
        fallback: 'Unable to submit 311 service request.',
      });
      return { ...order, photoError: photo ? await sendPhoto(order.work_order_number, photo) : '' };
    },
    done: (order) => {
      setSent(order);
      onSent(order.work_order_number || '');
    },
  });
  useLateContact(me, () => form.prefill(reporterOf(me)), accountContact);
  return { form, sent };
}

export type ServiceRequestAppForm = ReturnType<typeof useServiceRequest>['form'];

/** Where a request stands. The one that an emailed link names is looked up at once. */
export function useRequestLookup(linkedNumber: string) {
  const lookup = useStatusLookup<WorkOrderStatusOut>('/api/complaints/work-orders/public-lookup', 'work_order_number');
  const openLinked = useEffectEvent((number: string) => { void lookup.lookUp(number); });
  useEffect(() => { if (linkedNumber) openLinked(linkedNumber); }, [linkedNumber]);
  return lookup;
}
