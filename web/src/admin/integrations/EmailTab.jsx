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
import { formatDate } from '../../core/api.js';
import FormError from '../../core/FormError.jsx';
import EmailActions from './EmailActions.jsx';
import EmailServerFields from './EmailServerFields.jsx';

function EmailSummary({ emailCfg }) {
  return (
    <div
      style={{
        background: 'var(--cd-slate-50)',
        border: '1px solid var(--cd-slate-200)',
        borderRadius: 6,
        padding: '.75rem',
        marginBottom: '1rem',
        fontSize: '.88rem',
        display: 'grid',
        gap: '.25rem',
      }}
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
      <div className="between" style={{ marginBottom: '.75rem' }}>
        <div>
          <h2 style={{ margin: 0 }}>Outgoing Email Server (SMTP)</h2>
          <p className="muted" style={{ margin: '4px 0 0' }}>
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
        data-no-unsaved
        onSubmit={saveEmail}
        style={{ display: 'grid', gap: '.9rem', maxWidth: 560 }}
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
