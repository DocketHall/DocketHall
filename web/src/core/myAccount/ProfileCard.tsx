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
import type { ChangeEvent, FormEvent } from 'react';
import type { Setter } from '../componentTypes.js';
import type { NO_PROFILE } from './useAccountSummary.js';
import BusyButton from '../BusyButton.jsx';
import Field from '../Field.jsx';
import FormError from '../FormError.jsx';
import { EMAIL_LENGTH, PHONE_LENGTH } from '../contactLimits.js';

type Profile = typeof NO_PROFILE;

interface ProfileCardProps {
  account: { profile: Profile; setProfile: Setter<Profile> };
  username: string;
  actions: {
    handleSaveProfile: (event: FormEvent<HTMLFormElement>) => void;
    profileError?: unknown;
    savingProfile: boolean;
  };
}

export default function ProfileCard({ account, username, actions }: ProfileCardProps) {
  const { profile, setProfile } = account;
  const { handleSaveProfile, profileError, savingProfile } = actions;
  // As api/app/auth/usernames.py: a username that is an email address does not sign in once the address is another.
  const signsIn = username.includes('@') ? 'You sign in with this address.' : `You sign in with your username, ${username}, or with this address.`;
  const field = (name: keyof Profile) => ({
    name,
    value: profile[name],
    onChange: (e: ChangeEvent<HTMLInputElement>) => {
      const { value } = e.target;
      setProfile((p) => ({ ...p, [name]: value }));
    },
  });
  return (
    <div className="card">
      <h2 className="flush-top">Profile</h2>
      <form onSubmit={handleSaveProfile} className="form-stack">
        <div className="field-row">
          <Field label="First Name">
            <input {...field('first_name')} autoComplete="given-name" maxLength={100} />
          </Field>
          <Field label="Last Name">
            <input {...field('last_name')} autoComplete="family-name" maxLength={100} />
          </Field>
        </div>
        <div className="field-row">
          <Field label="Email address" hint={`${signsIn} After you change it, only the new address signs in, not the old one.`}>
            <input {...field('email')} type="email" autoComplete="email" maxLength={EMAIL_LENGTH} />
          </Field>
          <Field label="Phone (optional)" hint="Fills in the phone number on forms.">
            <input {...field('phone')} type="tel" autoComplete="tel" maxLength={PHONE_LENGTH} />
          </Field>
        </div>
        <FormError error={profileError} />
        <div className="form-actions">
          <BusyButton type="submit" className="btn primary" busy={savingProfile}>
            {savingProfile ? 'Saving…' : 'Save Profile'}
          </BusyButton>
        </div>
      </form>
    </div>
  );
}
