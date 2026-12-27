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
import Tag from '../../core/Tag.jsx';
import { formatDate } from '../../core/api.js';
import FormError from '../../core/FormError.jsx';
import EmailActions from './EmailActions.jsx';
import EmailServerFields from './EmailServerFields.jsx';
import type { EmailSettings } from './useEmailSettings.js';
import type { EmailConfig } from './types.js';
import { EMAIL_LENGTH } from '../../core/contactLimits.js';

function EmailSummary({ emailCfg }: { emailCfg: EmailConfig }) {
  return (
    <div
      className="surface box-pad gap-below stack-md small-text"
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

export default function EmailTab({ email, isManagedLocked }: { email: EmailSettings; isManagedLocked: boolean }) {
  const { emailCfg, testRecipient, setTestRecipient, emailMsg, emailSaveError, saveEmail } = email;
  return (
    <div className="card">
      <div className="between gap-below">
        <div>
          <h2 className="flush">Outgoing Email Server (SMTP)</h2>
          <p className="muted subtitle">
            Configure the municipal or organization SMTP server used to send notifications (e.g., Amazon SES, Microsoft 365, Google Workspace, SendGrid, or Gmail with an{' '}
            <a href="https://myaccount.google.com/apppasswords" target="_blank" rel="noreferrer">App Password<span className="sr-only"> (opens in new tab)</span></a>).
            Configure who receives each notification type inside each module&apos;s Preferences page.
          </p>
        </div>
        {emailCfg && (
          <Tag tone={emailCfg.configured ? 'ok' : 'danger'}>
            {emailCfg.configured ? 'Enabled' : (emailCfg.has_password && !emailCfg.enabled ? 'Configured (Disabled)' : 'Not Configured')}
          </Tag>
        )}
      </div>

      {!isManagedLocked && emailCfg?.has_password && <EmailSummary emailCfg={emailCfg} />}

      <form
        data-no-unsaved
        onSubmit={saveEmail}
        className="single-column column-narrow"
      >
        <FormError error={emailSaveError} fields={{ smtp_host: 'em-host', smtp_port: 'em-port', sender_email: 'em-sender', smtp_username: 'em-user', username: 'em-user' }} />
        {!isManagedLocked && <EmailServerFields email={email} />}

        {!isManagedLocked && (
          <div className="field">
            <label htmlFor="em-test-to">Test Email Recipient</label>
            <input
              id="em-test-to"
              type="email"
              maxLength={EMAIL_LENGTH}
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
