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
import { loadKnownContact, saveKnownContact } from '../../../../core/contactPrefill.js';
import { announce } from '../../../../core/announce.js';
import { validationError } from '../../../../core/http.js';
import { publicFetch } from '../../../../core/publicFetch.js';
import type { FormEvent } from 'react';
import type { UserPayload } from '../../../../core/types.js';
import type { Notice } from '../../types.js';

export type NoticeResponseState = ReturnType<typeof useNoticeResponse>;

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
  useEffect(() => {
    if (me?.email) {
      setRespForm((f) => (f.applicant_email ? f : { ...f, applicant_email: me.email! /* checked above */.trim() }));
    }
  }, [me?.email]);
  const [respMsg, setRespMsg] = useState('');
  const [respErr, setRespErr] = useState<unknown>(null);
  const [responding, setResponding] = useState(false);

  async function submitResponse(e: FormEvent, n: Notice) {
    e.preventDefault();
    if (responding) return;
    setRespMsg('');
    setRespErr(null);
    if (!respForm.applicant_email.trim() && !respForm.applicant_phone.trim()) {
      setRespErr(validationError([
        { loc: ['body', 'applicant_email'], msg: 'Enter an email address or a phone number, so the city can reach you.' },
        { loc: ['body', 'applicant_phone'], msg: '' },
      ]));
      return;
    }
    setResponding(true);
    try {
      await publicFetch(`/api/notices/public/${n.id}/respond`, { body: respForm, fallback: 'Submission failed' });
      saveKnownContact({
        name: respForm.applicant_name,
        email: respForm.applicant_email,
        phone: respForm.applicant_phone,
        organization: respForm.organization,
      });
      setRespForm((f) => ({ ...f, cover_note: '' }));
      const thanks = n.category === 'job' ? 'Application submitted!' : 'Plan-holder registration recorded!';
      setRespMsg(thanks);
      announce(thanks);
    } catch (err2) {
      setRespErr((err2 as Error /* publicFetch throws nothing else */).message ? err2 : 'Submission failed');
    } finally {
      setResponding(false);
    }
  }

  /** Opens the form under one notice, or closes it. */
  function toggleResponse(id: number) {
    setRespMsg('');
    setRespErr(null);
    setRespondId(respondId === id ? null : id);
  }

  return { respondId, toggleResponse, respForm, setRespForm, respMsg, respErr, responding, submitResponse };
}
