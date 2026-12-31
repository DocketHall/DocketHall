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
import { accountContact } from '../../../core/contactPrefill.js';
import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import { NOT_SENT, useAppForm } from '../../../core/form.js';
import { validationError } from '../../../core/http.js';
import { useStatusLookup } from '../../../core/useStatusLookup.js';
import type { UserPayload } from '../../../core/types.js';
import type { RecordsRequestReceipt } from '../types.js';
import type { RecordsRequestReceiptOut, RecordsRequestStatusOut } from '../../../core/apiTypes/index.js';

export const NO_REPLY = 'With no email or phone number, we cannot reply to you. You will get a request number, which is all you need to check on this request and download the records.';

/** What the panel says once a request is in. */
export type SentRequest = RecordsRequestReceipt & { email: string; noReply: boolean };

/** A public records request: the form, what came back, and the status lookup. Kept while the panel is closed. */
export function useFoiaRequest(me?: UserPayload | null) {
  const { name, email, phone } = accountContact(me);
  const [sent, setSent] = useState<SentRequest | null>(null);
  const lookup = useStatusLookup<RecordsRequestStatusOut>('/api/records/requests/public-lookup', 'request_number');
  // The request that an emailed link names.
  const [linkedNumber, setLinkedNumber] = useState('');

  const form = useAppForm({
    values: { requester_name: name, requester_email: email, requester_phone: phone, subject: '', description: '' },
    // The contact details stay for the next request.
    blankAfter: (values) => ({ ...values, subject: '', description: '' }),
    send: async (values) => {
      setSent(null);
      const subject = values.subject.trim();
      if (!subject) throw validationError([{ loc: ['body', 'subject'], msg: 'Say which records you are asking for.' }]);
      const replyTo = [values.requester_email, values.requester_phone].map((v) => v.trim()).filter(Boolean).join(' or ');
      const agreed = await confirmAction({
        title: 'Send this records request?',
        message: `You are asking for “${subject}”. ${replyTo ? `The city will reply to ${replyTo}.` : NO_REPLY}`,
        confirmLabel: 'Send Request',
        cancelLabel: 'Go Back',
        danger: false,
      });
      if (!agreed) return NOT_SENT;
      const receipt = await publicFetch<RecordsRequestReceiptOut>('/api/records/requests/public', {
        body: values,
        fallback: 'Unable to submit public records request.',
      });
      return { ...receipt, email: values.requester_email, noReply: !replyTo };
    },
    done: (receipt) => {
      setSent(receipt);
      lookup.setNumber(receipt.request_number || '');
      lookup.setFound(null);
    },
  });

  function openRequest(number: string) {
    setLinkedNumber(number);
    void lookup.lookUp(number);
  }

  return { form, sent, lookup, openRequest, linkedNumber };
}
