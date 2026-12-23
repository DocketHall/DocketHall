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

export default function ApplicantFields({ form, isReq, forSomeoneElse }) {
  const {
    applicantName, applicantEmail, applicantPhone,
    setApplicantName, setApplicantEmail, setApplicantPhone,
  } = form;
  return (
    <div className="row" style={{ marginBottom: '.75rem' }}>
      <div className="field" style={{ flex: 2, minWidth: '220px' }}>
        <label htmlFor="perm-app-name">Applicant Full Name (required)</label>
        <input id="perm-app-name" autoComplete="name" required value={applicantName} onChange={(e) => setApplicantName(e.target.value)} />
      </div>
      <div className="field" style={{ flex: 1, minWidth: '180px' }}>
        <label htmlFor="perm-app-email">Email{isReq('applicant_email') ? ' (required)' : ''}</label>
        <input id="perm-app-email" type="email" autoComplete="email" required={isReq('applicant_email')} value={applicantEmail} onChange={(e) => setApplicantEmail(e.target.value)} aria-describedby="perm-app-email-help" />
        <span id="perm-app-email-help" className="muted" style={{ fontSize: '.78rem' }}>
          {forSomeoneElse ? 'Updates about this permit are sent to this address.' : <>Email updates go to your account&rsquo;s verified address.</>}
        </span>
      </div>
      <div className="field" style={{ flex: 1, minWidth: '160px' }}>
        <label htmlFor="perm-app-phone">Phone{isReq('applicant_phone') ? ' (required)' : ''}</label>
        <input id="perm-app-phone" type="tel" autoComplete="tel" required={isReq('applicant_phone')} value={applicantPhone} onChange={(e) => setApplicantPhone(e.target.value)} />
      </div>
    </div>
  );
}
