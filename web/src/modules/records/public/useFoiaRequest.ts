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

import { useEffect, useRef, useState } from 'react';
import { announce } from '../../../core/announce.js';
import { loadKnownContact, saveKnownContact } from '../../../core/contactPrefill.js';
import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import { validationError } from '../../../core/http.js';
import { publicFetch } from '../../../core/publicFetch.js';
import type { FormEvent } from 'react';
import type { UserPayload } from '../../../core/types.js';
import type { RecordsRequestReceipt, RecordsRequestStatus, Thrown } from '../types.js';

export const NO_REPLY = 'With no email or phone number, we cannot reply to you. You will get a request number, which is all you need to check on this request and download the records.';

/** A public records request: the form, what came back, and the status lookup. Kept while the panel is closed. */
export function useFoiaRequest(me?: UserPayload | null) {
  const initialContact = loadKnownContact(me);
  const [foiaForm, setFoiaForm] = useState({
    requester_name: initialContact.name,
    requester_email: initialContact.email,
    requester_phone: initialContact.phone,
    subject: '',
    description: '',
  });
  useEffect(() => {
    if (me?.email) {
      setFoiaForm((f) => (f.requester_email ? f : { ...f, requester_email: me.email!.trim() }));
    }
  }, [me?.email]);
  const [foiaResult, setFoiaResult] = useState<(RecordsRequestReceipt & { noReply: boolean }) | null>(null);
  const [foiaErr, setFoiaErr] = useState<unknown>(null);
  const [foiaSubmitting, setFoiaSubmitting] = useState(false);
  // Set before the confirmation opens, when a second press must do nothing yet.
  const sendingRef = useRef(false);
  const [foiaLookupNum, setFoiaLookupNum] = useState('');
  // The request that an emailed link names.
  const [linkedNumber, setLinkedNumber] = useState('');
  const [foiaLookupRes, setFoiaLookupRes] = useState<RecordsRequestStatus | null>(null);
  const [foiaLookupErr, setFoiaLookupErr] = useState<unknown>(null);
  const [foiaLookupBusy, setFoiaLookupBusy] = useState(false);

  async function submitFoia(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (sendingRef.current) return;
    setFoiaErr(null);
    const subject = foiaForm.subject.trim();
    if (!subject) {
      setFoiaErr(validationError([{ loc: ['body', 'subject'], msg: 'Say which records you are asking for.' }]));
      return;
    }
    const replyTo = [foiaForm.requester_email, foiaForm.requester_phone].map((v) => v.trim()).filter(Boolean).join(' or ');
    sendingRef.current = true;
    try {
      const agreed = await confirmAction({
        title: 'Send this records request?',
        message: `You are asking for “${subject}”. ${replyTo ? `The city will reply to ${replyTo}.` : NO_REPLY}`,
        confirmLabel: 'Send Request',
        cancelLabel: 'Go Back',
        danger: false,
      });
      if (!agreed) return;
      setFoiaSubmitting(true);
      const result = await publicFetch('/api/records/requests/public', {
        body: foiaForm,
        fallback: 'Unable to submit public records request.',
      });
      setFoiaResult({ ...result, noReply: !replyTo });
      setFoiaLookupNum(result.request_number || '');
      setFoiaLookupRes(null);
      saveKnownContact({
        name: foiaForm.requester_name,
        email: foiaForm.requester_email,
        phone: foiaForm.requester_phone,
      });
      setFoiaForm((f) => ({ ...f, subject: '', description: '' }));
    } catch (err) {
      setFoiaErr(err);
    } finally {
      sendingRef.current = false;
      setFoiaSubmitting(false);
    }
  }

  function openRequest(number: string) {
    setLinkedNumber(number);
    setFoiaLookupNum(number);
    lookUpFoia(undefined, number);
  }

  async function lookUpFoia(e?: FormEvent<HTMLFormElement>, named?: string) {
    e?.preventDefault?.();
    if (foiaLookupBusy) return;
    setFoiaLookupErr(null);
    setFoiaLookupRes(null);
    const number = (named ?? foiaLookupNum).trim();
    if (!number) {
      const msg = 'Enter the request number you were given.';
      setFoiaLookupErr({ message: msg, detail: [{ loc: ['query', 'request_number'], msg }] });
      return;
    }
    setFoiaLookupBusy(true);
    try {
      const found = await publicFetch(
        `/api/records/requests/public-lookup?request_number=${encodeURIComponent(number)}`,
        { fallback: 'The status could not be checked. Please try again.' },
      );
      setFoiaLookupRes(found);
      announce(`${found.request_number}: ${found.status}`);
    } catch (err) {
      const msg = (err as Thrown).message || 'The status could not be checked. Please try again.';
      setFoiaLookupErr({ message: msg, detail: [{ loc: ['query', 'request_number'], msg }] });
    } finally {
      setFoiaLookupBusy(false);
    }
  }

  return {
    foiaForm, setFoiaForm, foiaResult, foiaErr, foiaSubmitting, submitFoia,
    foiaLookupNum, setFoiaLookupNum, foiaLookupRes, foiaLookupErr, foiaLookupBusy, lookUpFoia, openRequest, linkedNumber,
  };
}
