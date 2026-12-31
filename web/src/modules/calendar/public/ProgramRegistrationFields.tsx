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
import type { AppForm } from '../../../core/form.js';
import type { RegistrationDraft } from './useProgramRegistration.js';
import ContactHint from '../../../core/ContactHint.jsx';
import { EMAIL_LENGTH, PHONE_LENGTH } from '../../../core/contactLimits.js';

export default function ProgramRegistrationFields({ form }: { form: AppForm<RegistrationDraft> }) {
  return (
    <>
      <fieldset className="form-section">
        <legend>Who is taking part</legend>
        <div className="field-row">
          <Field label="Participant Name" required>
            <input autoComplete="name" maxLength={160} {...form.register('participant_name')} />
          </Field>
          <Field label="Participant Age (optional)">
            <input maxLength={40} {...form.register('participant_age')} />
          </Field>
        </div>
        <Field label="Parent / Guardian (if youth)">
          <input maxLength={160} {...form.register('guardian_name')} />
        </Field>
        <Field label="Emergency Contact (optional)" hint="A name and a phone number.">
          <input maxLength={200} {...form.register('emergency_contact')} />
        </Field>
        <Field label="Notes / Allergies (optional)">
          <textarea rows={2} maxLength={2000} {...form.register('notes')} />
        </Field>
      </fieldset>
      <fieldset className="form-section">
        <legend>How to reach you</legend>
        <ContactHint />
        <div className="field-row">
          <Field label="Contact Email">
            <input type="email" autoComplete="email" maxLength={EMAIL_LENGTH} {...form.register('contact_email')} />
          </Field>
          <Field label="Contact Phone">
            <input type="tel" autoComplete="tel" maxLength={PHONE_LENGTH} {...form.register('contact_phone')} />
          </Field>
        </div>
      </fieldset>
    </>
  );
}
