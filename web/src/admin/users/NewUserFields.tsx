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
import RequiredMark from '../../core/RequiredMark.jsx';
import type { NewUserForm } from './useNewUserForm.js';
import { EMAIL_LENGTH } from '../../core/contactLimits.js';

/** The name, email and title fields of the Add User form. */
export default function NewUserFields({ form }: { form: NewUserForm }) {
  const { firstName, setFirstName, lastName, setLastName, email, setEmail, title, setTitle } = form;
  return (
    <>
      <div className="field">
        <label htmlFor="new-email">Email<RequiredMark /></label>
        <input
          id="new-email"
          type="email"
          maxLength={EMAIL_LENGTH}
          required
          autoComplete="email"
          placeholder="e.g. jsmith@city.gov"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
      </div>
      <div className="field">
        <label htmlFor="new-first-name">First Name (optional)</label>
        <input
          id="new-first-name"
          maxLength={100}
          placeholder="e.g. Jane"
          value={firstName}
          onChange={(e) => setFirstName(e.target.value)}
        />
      </div>
      <div className="field">
        <label htmlFor="new-last-name">Last Name (optional)</label>
        <input
          id="new-last-name"
          maxLength={100}
          placeholder="e.g. Smith"
          value={lastName}
          onChange={(e) => setLastName(e.target.value)}
        />
      </div>
      <div className="field">
        <label htmlFor="new-title">Department / Title (optional)</label>
        <input
          id="new-title"
          placeholder="e.g. City Engineer, Planning"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
        />
      </div>
    </>
  );
}
