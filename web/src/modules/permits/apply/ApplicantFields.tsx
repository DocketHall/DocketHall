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
import Field from '../../../core/Field.jsx';
import type { ApplicationForm } from './useApplicationFields.js';
import type { Labels } from './applicationLabels.js';
import ContactHint from '../../../core/ContactHint.jsx';
import { EMAIL_LENGTH, PHONE_LENGTH } from '../../../core/contactLimits.js';

export default function ApplicantFields({ form, isReq, labels, forSomeoneElse, needsContact }: {
  form: ApplicationForm; isReq: (field: string) => boolean; labels: Labels; forSomeoneElse: boolean; needsContact?: boolean;
}) {
  const {
    applicantName, applicantEmail, applicantPhone,
    setApplicantName, setApplicantEmail, setApplicantPhone,
  } = form;
  return (
    <>
      <Field label={labels.applicant_name} required>
        <input id="perm-app-name" name="applicant_name" autoComplete="name" maxLength={500} value={applicantName} onChange={(e) => setApplicantName(e.target.value)} />
      </Field>
      {needsContact && <ContactHint />}
      <div className="field-row">
        <Field label={labels.applicant_email} required={isReq('applicant_email')}
          hint={forSomeoneElse ? 'Updates about this permit are sent to this address.' : 'Email updates go to your account’s verified address.'}
        >
          <input id="perm-app-email" name="applicant_email" type="email" autoComplete="email" maxLength={EMAIL_LENGTH} value={applicantEmail} onChange={(e) => setApplicantEmail(e.target.value)} />
        </Field>
        <Field label={labels.applicant_phone} required={isReq('applicant_phone')}>
          <input id="perm-app-phone" name="applicant_phone" type="tel" autoComplete="tel" maxLength={PHONE_LENGTH} value={applicantPhone} onChange={(e) => setApplicantPhone(e.target.value)} />
        </Field>
      </div>
    </>
  );
}
