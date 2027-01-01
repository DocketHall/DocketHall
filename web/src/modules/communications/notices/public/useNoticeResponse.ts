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
import { useAppForm } from '../../../../core/form.js';
import { loadKnownContact, useLateContact, saveKnownContact } from '../../../../core/contactPrefill.js';
import { receiptNote } from '../../../../core/receiptNote.js';
import type { UserPayload } from '../../../../core/types.js';
import type { NoticeResponseReceiptOut } from '../../../../core/apiTypes/index.js';

export type NoticeResponseState = ReturnType<typeof useNoticeResponse>;

/** What the person is told once the response has arrived: its number, and whether the email was held back. */
interface SentResponse {
  id: number;
  note: string;
}

/** A job application or plan-holder registration. Kept by the tab, so it survives moving between notices. */
export function useNoticeResponse(me?: UserPayload | null) {
  const [respondId, setRespondId] = useState<number | null>(null);
  const [sent, setSent] = useState<SentResponse | null>(null);
  const [blank, setBlank] = useState(() => {
    const known = loadKnownContact(me);
    return { applicant_name: known.name, applicant_email: known.email, applicant_phone: known.phone, organization: known.organization, cover_note: '' };
  });
  const form = useAppForm({
    values: blank,
    send: (values) => publicFetch<NoticeResponseReceiptOut>(`/api/notices/public/${respondId}/respond`, { body: values, fallback: 'Submission failed' }),
    done: (saved, values) => {
      saveKnownContact({ name: values.applicant_name, email: values.applicant_email, phone: values.applicant_phone, organization: values.organization });
      // The next response is from the same person.
      setBlank({ ...values, cover_note: '' });
      setSent({ id: saved.id, note: receiptNote(saved.receipt_held_back, values.applicant_email) });
    },
  });
  useLateContact(me, ({ name, email, phone, organization }) => (
    form.prefill({ applicant_name: name, applicant_email: email, applicant_phone: phone, organization })
  ));

  /** Opens the form under one notice, or closes it. */
  function toggleResponse(id: number) {
    setSent(null);
    form.setError(null);
    setRespondId(respondId === id ? null : id);
  }

  return { respondId, toggleResponse, form, sent };
}
