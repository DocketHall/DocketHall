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
import type { AccountUser } from '../componentTypes.js';
import { api } from '../api.js';
import BusyButton from '../BusyButton.jsx';
import Field from '../Field.jsx';
import Form from '../Form.jsx';
import { EMAIL_LENGTH, PHONE_LENGTH } from '../contactLimits.js';
import { saveKnownContact } from '../contactPrefill.js';
import { NOT_SENT, useAppForm } from '../form.js';
import { formPayload } from '../formFields.js';
import { refresh } from '../loaded.js';
import { useToast } from '../toast.jsx';
import type { MyAccountProfileOut } from '../apiTypes/index.js';

const NO_PROFILE = { first_name: '', last_name: '', email: '', phone: '' };

export default function ProfileCard({ user }: { user: AccountUser }) {
  const showToast = useToast();
  const form = useAppForm({
    values: formPayload(NO_PROFILE, user),
    send: async (_values, { changes }) => {
      if (!Object.keys(changes).length) {
        showToast('No changes to save', 'ok');
        return NOT_SENT;
      }
      const body = Object.fromEntries(Object.entries(changes).map(([key, value]) => [key, value.trim()]));
      return api<MyAccountProfileOut>('/api/my-account/profile', { method: 'PUT', body: JSON.stringify(body) });
    },
    done: async (_answer, values) => {
      const { first_name, last_name, email, phone } = formPayload(NO_PROFILE, values);
      saveKnownContact({ name: [first_name, last_name].filter(Boolean).join(' '), email, phone });
      showToast('Profile updated', 'ok');
      await refresh('/api/my-account', '/api/me');
    },
  });
  // As api/app/auth/usernames.py: a username that is an email address does not sign in once the address is another.
  const signsIn = user.username.includes('@') ? 'You sign in with this address.' : `You sign in with your username, ${user.username}, or with this address.`;
  return (
    <div className="card">
      <h2 className="flush-top">Profile</h2>
      <Form of={form} className="form-stack">
        <div className="field-row">
          <Field label="First Name">
            <input {...form.register('first_name')} autoComplete="given-name" maxLength={100} />
          </Field>
          <Field label="Last Name">
            <input {...form.register('last_name')} autoComplete="family-name" maxLength={100} />
          </Field>
        </div>
        <div className="field-row">
          <Field label="Email address" hint={`${signsIn} After you change it, only the new address signs in, not the old one.`}>
            <input {...form.register('email')} type="email" autoComplete="email" maxLength={EMAIL_LENGTH} />
          </Field>
          <Field label="Phone (optional)" hint="Fills in the phone number on forms.">
            <input {...form.register('phone')} type="tel" autoComplete="tel" maxLength={PHONE_LENGTH} />
          </Field>
        </div>
        <div className="form-actions">
          <BusyButton type="submit" className="btn primary" busy={form.busy}>
            {form.busy ? 'Saving…' : 'Save Profile'}
          </BusyButton>
        </div>
      </Form>
    </div>
  );
}
