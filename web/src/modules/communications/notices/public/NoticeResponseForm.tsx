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

import React from 'react';
import RequiredMark from '../../../../core/RequiredMark.jsx';
import BusyButton from '../../../../core/BusyButton.jsx';
import FormError from '../../../../core/FormError.jsx';
import SentConfirmation from '../../../../core/SentConfirmation.jsx';
import type { Notice } from '../../types.js';
import type { NoticeResponseState } from './useNoticeResponse.js';
import ContactHint from '../../../../core/ContactHint.jsx';
import { EMAIL_LENGTH, PHONE_LENGTH } from '../../../../core/contactLimits.js';

export default function NoticeResponseForm({ n, response }: { n: Notice; response: NoticeResponseState }) {
  const { respForm, setRespForm, sent, respErr, responding, submitResponse } = response;
  const what = n.category === 'job' ? 'application' : 'registration';

  if (sent) {
    return (
      <SentConfirmation key={sent.id} heading={<>Your {what} was received. Its number is <span className="reference">#{sent.id}</span></>}>
        <p>You do not need to send it again. Keep the number: City Hall can find your {what} by it. {sent.note}</p>
      </SentConfirmation>
    );
  }

  return (
    <form
      className="surface box-pad list-grid gap-above"
      onSubmit={(e) => submitResponse(e, n)}
    >
      <strong>{n.category === 'job' ? 'Online Job Application' : 'Vendor / Plan-Holder Registration'}</strong>
      <ContactHint />
      <div className="row gap-sm">
        <label className="labelled-field">
          <span>Full Name<RequiredMark /></span>
          <input name="applicant_name" maxLength={200} required autoComplete="name" value={respForm.applicant_name} onChange={(e) => { const { value } = e.target; setRespForm((f) => ({ ...f, applicant_name: value })); }} />
        </label>
        <label className="labelled-field">
          <span>Email</span>
          <input name="applicant_email" type="email" maxLength={EMAIL_LENGTH} autoComplete="email" value={respForm.applicant_email} onChange={(e) => { const { value } = e.target; setRespForm((f) => ({ ...f, applicant_email: value })); }} />
        </label>
        <label className="labelled-field">
          <span>Phone</span>
          <input name="applicant_phone" type="tel" maxLength={PHONE_LENGTH} autoComplete="tel" value={respForm.applicant_phone} onChange={(e) => { const { value } = e.target; setRespForm((f) => ({ ...f, applicant_phone: value })); }} />
        </label>
      </div>
      {n.category === 'bid' && (
        <label>
          <span>Company / Organization</span>
          <input name="organization" autoComplete="organization" value={respForm.organization} onChange={(e) => { const { value } = e.target; setRespForm((f) => ({ ...f, organization: value })); }} />
        </label>
      )}
      <label>
        <span>{n.category === 'job' ? 'Qualifications or cover note' : 'Notes or trade categories'}</span>
        <textarea name="cover_note" rows={2} value={respForm.cover_note} onChange={(e) => { const { value } = e.target; setRespForm((f) => ({ ...f, cover_note: value })); }} />
      </label>
      <div className="actions">
        <BusyButton type="submit" className="btn sm primary" busy={responding}>{responding ? 'Submitting…' : 'Submit'}</BusyButton>
      </div>
      <FormError error={respErr} />
    </form>
  );
}
