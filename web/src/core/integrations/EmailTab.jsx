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
import { formatDate } from '../api.js';
import FormError from '../FormError.jsx';
import EmailActions from './EmailActions.jsx';
import EmailServerFields from './EmailServerFields.jsx';

function EmailSummary({ emailCfg }) {
  return (
    <div
      className="u-background-slate-50 u-border-1px-solid-slate-200 u-border-radius-6px u-padding-0p75rem u-margin-bottom-1rem u-font-size-0p88rem u-display-grid u-gap-0p25rem"
    >
      <div><strong>SMTP Server:</strong> <code>{emailCfg.smtp_host}:{emailCfg.smtp_port}</code></div>
      {emailCfg.smtp_username && <div><strong>SMTP Username:</strong> <code>{emailCfg.smtp_username}</code></div>}
      <div><strong>Sender Account:</strong> {emailCfg.sender_email}</div>
      <div><strong>Stored Password / App Password:</strong> <code>{emailCfg.password_masked}</code></div>
      <div><strong>Last Test Email:</strong> {emailCfg.validated_at ? formatDate(emailCfg.validated_at) : 'Not tested yet'}</div>
      {emailCfg.last_status && <div><strong>Status:</strong> {emailCfg.last_status}</div>}
    </div>
  );
}

export default function EmailTab({ email, isManagedLocked }) {
  const { emailCfg, testRecipient, setTestRecipient, emailMsg, emailSaveError, saveEmail } = email;
  return (
    <div className="card">
      <div className="between u-margin-bottom-0p75rem">
        <div>
          <h2 className="u-margin-0">Outgoing Email Server (SMTP)</h2>
          <p className="muted u-margin-4px-0-0">
            Configure the municipal or organization SMTP server used to send notifications (e.g., Amazon SES, Microsoft 365, Google Workspace, SendGrid, or Gmail with an{' '}
            <a href="https://myaccount.google.com/apppasswords" target="_blank" rel="noreferrer">App Password<span className="sr-only"> (opens in new tab)</span></a>).
            Configure who receives each notification type inside each module&apos;s Preferences page.
          </p>
        </div>
        {emailCfg && (
          <span className={`badge ${emailCfg.configured ? 'active' : 'disabled'}`}>
            {emailCfg.configured ? 'Enabled' : (emailCfg.has_password && !emailCfg.enabled ? 'Configured (Disabled)' : 'Not Configured')}
          </span>
        )}
      </div>

      {!isManagedLocked && emailCfg?.has_password && <EmailSummary emailCfg={emailCfg} />}

      <form
        onSubmit={saveEmail}
        className="u-display-grid u-gap-0p9rem u-max-width-560px"
      >
        <FormError error={emailSaveError} fields={{ smtp_host: 'em-host', smtp_port: 'em-port', sender_email: 'em-sender', smtp_username: 'em-user', username: 'em-user' }} />
        {!isManagedLocked && <EmailServerFields email={email} />}

        {!isManagedLocked && (
          <div className="field">
            <label htmlFor="em-test-to">Test Email Recipient</label>
            <input
              id="em-test-to"
              type="email"
              autoComplete="email"
              placeholder="Enter email address to send a test message"
              value={testRecipient}
              onChange={(e) => setTestRecipient(e.target.value)}
            />
          </div>
        )}

        <EmailActions email={email} isManagedLocked={isManagedLocked} />

        {emailMsg.text && (
          <div className={emailMsg.isError ? 'error-msg' : 'ok-msg'} role={emailMsg.isError ? 'alert' : 'status'}>
            {emailMsg.text}
          </div>
        )}
      </form>
    </div>
  );
}
