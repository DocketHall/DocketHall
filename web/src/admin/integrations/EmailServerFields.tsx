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
import Field from '../../core/Field.jsx';
import EmailPasswordField from './EmailPasswordField.jsx';
import type { EmailSettings } from './useEmailSettings.js';
import { EMAIL_LENGTH } from '../../core/contactLimits.js';

export default function EmailServerFields({ email }: { email: EmailSettings }) {
  const { smtpHost, setSmtpHost, smtpPort, setSmtpPort, smtpUsername, setSmtpUsername, senderEmail, setSenderEmail, emailEnabled, setEmailEnabled } = email;
  return (
    <>
      <div className="card-grid">
        <Field label="SMTP Host" required>
          <input
            id="em-host" placeholder="smtp.gmail.com"
            value={smtpHost}
            onChange={(e) => setSmtpHost(e.target.value)}
          />
        </Field>
        <Field label="SMTP Port" required>
          <input
            id="em-port"
            type="number" min={1}
            max={65535}
            value={smtpPort}
            onChange={(e) => setSmtpPort(e.target.value)}
          />
        </Field>
      </div>

      <Field label="Sender Email (From Address)" required>
        <input
          id="em-sender"
          type="email"
          maxLength={EMAIL_LENGTH} autoComplete="email" placeholder="e.g. notifications@cityofexample.gov"
          value={senderEmail}
          onChange={(e) => setSenderEmail(e.target.value)}
        />
      </Field>

      <div className="field">
        <label htmlFor="em-user">SMTP Username (optional — leave blank if same as Sender Email; required for Amazon SES e.g. AKIA… or SendGrid &ldquo;apikey&rdquo;)</label>
        <input
          id="em-user"
          type="text"
          autoComplete="off"
          placeholder="Leave blank to use Sender Email, or enter SES SMTP username"
          value={smtpUsername}
          onChange={(e) => setSmtpUsername(e.target.value)}
        />
      </div>

      <EmailPasswordField email={email} />

      <label className="check-option">
        <input
          type="checkbox"
          checked={emailEnabled}
          onChange={(e) => setEmailEnabled(e.target.checked)}
        />
        <span>Enable outgoing email notifications</span>
      </label>
    </>
  );
}
