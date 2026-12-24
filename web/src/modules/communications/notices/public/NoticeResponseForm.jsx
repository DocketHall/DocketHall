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
import BusyButton from '../../../../core/BusyButton.jsx';
import FormError from '../../../../core/FormError.jsx';

export default function NoticeResponseForm({ n, response }) {
  const { respForm, setRespForm, respMsg, respErr, responding, submitResponse } = response;

  return (
    <form
      style={{ marginTop: '.65rem', padding: '.75rem', border: '1px solid var(--cd-slate-300)', borderRadius: 8, background: 'var(--cd-slate-50)', display: 'grid', gap: '.5rem' }}
      onSubmit={(e) => submitResponse(e, n)}
    >
      <strong>{n.category === 'job' ? 'Online Job Application' : 'Vendor / Plan-Holder Registration'}</strong>
      <p className="field-hint">Give an email address or a phone number, so the city can reach you.</p>
      <div className="row" style={{ gap: '.5rem' }}>
        <label style={{ flex: 1, minWidth: 'min(100%, 180px)' }}>
          <span>Full Name *</span>
          <input name="applicant_name" maxLength={200} required autoComplete="name" value={respForm.applicant_name} onChange={(e) => { const { value } = e.target; setRespForm((f) => ({ ...f, applicant_name: value })); }} />
        </label>
        <label style={{ flex: 1, minWidth: 'min(100%, 180px)' }}>
          <span>Email</span>
          <input name="applicant_email" type="email" maxLength={254} autoComplete="email" value={respForm.applicant_email} onChange={(e) => { const { value } = e.target; setRespForm((f) => ({ ...f, applicant_email: value })); }} />
        </label>
        <label style={{ flex: 1, minWidth: 'min(100%, 180px)' }}>
          <span>Phone</span>
          <input name="applicant_phone" type="tel" maxLength={40} autoComplete="tel" value={respForm.applicant_phone} onChange={(e) => { const { value } = e.target; setRespForm((f) => ({ ...f, applicant_phone: value })); }} />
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
        {respMsg && <span className="muted" style={{ fontSize: '.86rem' }}>{respMsg}</span>}
      </div>
      <FormError error={respErr} />
    </form>
  );
}
