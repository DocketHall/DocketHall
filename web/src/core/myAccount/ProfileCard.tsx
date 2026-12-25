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
import type { Profile, Setter } from '../componentTypes.js';
import BusyButton from '../BusyButton.jsx';
import Field from '../Field.jsx';
import FormError from '../FormError.jsx';

interface ProfileCardProps {
  account: { profile: Profile; setProfile: Setter<Profile> };
  actions: {
    handleSaveProfile: (event: FormEvent<HTMLFormElement>) => void;
    profileError?: unknown;
    savingProfile: boolean;
  };
}

export default function ProfileCard({ account, actions }: ProfileCardProps) {
  const { profile, setProfile } = account;
  const { handleSaveProfile, profileError, savingProfile } = actions;
  const field = (name: string) => ({
    name,
    value: profile[name],
    onChange: (e: ChangeEvent<HTMLInputElement | HTMLSelectElement>) => {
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
          <Field label="Email address">
            <input {...field('email')} type="email" autoComplete="email" maxLength={254} />
          </Field>
          <Field label="Phone (optional)" hint="Fills in the phone number on forms.">
            <input {...field('phone')} type="tel" autoComplete="tel" maxLength={40} />
          </Field>
        </div>
        <Field label="Best way to reach you" hint="Only you see this for now. It does not change the emails the city already sends you.">
          <select {...field('preferred_contact')}>
            <option value="">No preference</option>
            <option value="email">Email</option>
            <option value="phone">Phone call</option>
            <option value="text">Text message</option>
          </select>
        </Field>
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
