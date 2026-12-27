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
import type { ChangeEvent } from 'react';
import ContactHint from '../../../core/ContactHint.jsx';
import { EMAIL_LENGTH, PHONE_LENGTH } from '../../../core/contactLimits.js';

/** The registration form as typed. */
export interface RegistrationDraft {
  participant_name: string;
  participant_age: string;
  guardian_name: string;
  contact_email: string;
  contact_phone: string;
  emergency_contact: string;
  notes: string;
}

export default function ProgramRegistrationFields({ regForm, setReg }: {
  regForm: RegistrationDraft;
  setReg: (e: ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => void;
}) {
  return (
    <>
      <fieldset className="form-section">
        <legend>Who is taking part</legend>
        <div className="field-row">
          <Field label="Participant Name" required>
            <input name="participant_name" autoComplete="name" maxLength={160} value={regForm.participant_name} onChange={setReg} />
          </Field>
          <Field label="Participant Age (optional)">
            <input name="participant_age" maxLength={40} value={regForm.participant_age} onChange={setReg} />
          </Field>
        </div>
        <Field label="Parent / Guardian (if youth)">
          <input name="guardian_name" maxLength={160} value={regForm.guardian_name} onChange={setReg} />
        </Field>
        <Field label="Emergency Contact (optional)" hint="A name and a phone number.">
          <input name="emergency_contact" maxLength={200} value={regForm.emergency_contact} onChange={setReg} />
        </Field>
        <Field label="Notes / Allergies (optional)">
          <textarea name="notes" rows={2} maxLength={2000} value={regForm.notes} onChange={setReg} />
        </Field>
      </fieldset>
      <fieldset className="form-section">
        <legend>How to reach you</legend>
        <ContactHint />
        <div className="field-row">
          <Field label="Contact Email">
            <input name="contact_email" type="email" autoComplete="email" maxLength={EMAIL_LENGTH} value={regForm.contact_email} onChange={setReg} />
          </Field>
          <Field label="Contact Phone">
            <input name="contact_phone" type="tel" autoComplete="tel" maxLength={PHONE_LENGTH} value={regForm.contact_phone} onChange={setReg} />
          </Field>
        </div>
      </fieldset>
    </>
  );
}
