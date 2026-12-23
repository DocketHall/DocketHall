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
import BusyButton from '../BusyButton.jsx';
import FormError from '../FormError.jsx';

export default function ProfileCard({ account, actions }) {
  const { firstNameInput, setFirstNameInput, lastNameInput, setLastNameInput, emailInput, setEmailInput } = account;
  const { handleSaveProfile, profileError, savingProfile } = actions;
  return (
    <div className="card">
      <h2 style={{ marginTop: 0 }}>Profile</h2>
        <form onSubmit={handleSaveProfile} className="row" style={{ gap: '.5rem', alignItems: 'flex-end', flexWrap: 'wrap' }}>
          <FormError error={profileError} fields={{ first_name: 'my-account-first-name', last_name: 'my-account-last-name', email: 'my-account-email' }} />
          <div className="field" style={{ flex: 1, minWidth: 160, marginBottom: 0 }}>
            <label htmlFor="my-account-first-name">First Name</label>
            <input
              id="my-account-first-name"
              type="text"
              autoComplete="given-name"
              maxLength={100}
              value={firstNameInput}
              onChange={e => setFirstNameInput(e.target.value)}
              placeholder="Jane"
            />
          </div>
          <div className="field" style={{ flex: 1, minWidth: 160, marginBottom: 0 }}>
            <label htmlFor="my-account-last-name">Last Name</label>
            <input
              id="my-account-last-name"
              type="text"
              autoComplete="family-name"
              maxLength={100}
              value={lastNameInput}
              onChange={e => setLastNameInput(e.target.value)}
              placeholder="Doe"
            />
          </div>
          <div className="field" style={{ flex: 1, minWidth: 240, marginBottom: 0 }}>
            <label htmlFor="my-account-email">Email address</label>
            <input
              id="my-account-email"
              type="email"
              autoComplete="email"
              value={emailInput}
              onChange={e => setEmailInput(e.target.value)}
              placeholder="you@example.com"
            />
          </div>
          <BusyButton type="submit" className="btn primary" busy={savingProfile}>
            {savingProfile ? 'Saving…' : 'Save Profile'}
          </BusyButton>
        </form>
      </div>
  );
}
