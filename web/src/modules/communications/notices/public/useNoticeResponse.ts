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
import { publicFetch } from '../../../../core/publicFetch.js';
import { loadKnownContact, useLateContact, fillBlanks, saveKnownContact } from '../../../../core/contactPrefill.js';
import { receiptNote } from '../../../../core/receiptNote.js';
import type { FormEvent } from 'react';
import type { UserPayload } from '../../../../core/types.js';
import type { Notice } from '../../types.js';
import type { NoticeResponseReceiptOut } from '../../../../core/apiTypes/index.js';

export type NoticeResponseState = ReturnType<typeof useNoticeResponse>;

/** What the person is told once the response has arrived: its number, and whether the email was held back. */
interface SentResponse {
  id: number;
  note: string;
}

/** A job application or plan-holder registration. Kept by the tab, so it survives moving between notices. */
export function useNoticeResponse(me?: UserPayload | null) {
  const initialContact = loadKnownContact(me);
  const [respondId, setRespondId] = useState<number | null>(null);
  const [respForm, setRespForm] = useState({
    applicant_name: initialContact.name,
    applicant_email: initialContact.email,
    applicant_phone: initialContact.phone,
    organization: initialContact.organization,
    cover_note: '',
  });
  useLateContact(me, ({ name, email, phone, organization }) => (
    setRespForm((typed) => fillBlanks(typed, { applicant_name: name, applicant_email: email, applicant_phone: phone, organization }))
  ));
  const [sent, setSent] = useState<SentResponse | null>(null);
  const [respErr, setRespErr] = useState<unknown>(null);
  const [responding, setResponding] = useState(false);

  async function submitResponse(e: FormEvent, n: Notice) {
    e.preventDefault();
    if (responding) return;
    setRespErr(null);
    setResponding(true);
    try {
      const saved = await publicFetch<NoticeResponseReceiptOut>(`/api/notices/public/${n.id}/respond`, { body: respForm, fallback: 'Submission failed' });
      saveKnownContact({
        name: respForm.applicant_name,
        email: respForm.applicant_email,
        phone: respForm.applicant_phone,
        organization: respForm.organization,
      });
      setRespForm((f) => ({ ...f, cover_note: '' }));
      setSent({ id: saved.id, note: receiptNote(saved.receipt_held_back, respForm.applicant_email) });
    } catch (err2) {
      setRespErr((err2 as Error /* publicFetch throws nothing else */).message ? err2 : 'Submission failed');
    } finally {
      setResponding(false);
    }
  }

  /** Opens the form under one notice, or closes it. */
  function toggleResponse(id: number) {
    setSent(null);
    setRespErr(null);
    setRespondId(respondId === id ? null : id);
  }

  return { respondId, toggleResponse, respForm, setRespForm, sent, respErr, responding, submitResponse };
}
