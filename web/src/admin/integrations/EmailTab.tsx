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

import React, { useState } from 'react';
import Tag from '../../core/Tag.jsx';
import { api, formatDate } from '../../core/api.js';
import BusyButton from '../../core/BusyButton.jsx';
import Form from '../../core/Form.jsx';
import { useAppForm } from '../../core/form.js';
import type { AppForm } from '../../core/form.js';
import { useToast } from '../../core/toast.jsx';
import { useApi } from '../../core/useApi.js';
import EmailServerFields from './EmailServerFields.jsx';
import SectionLoadError from './SectionLoadError.jsx';
import { DEFAULT_HOST, DEFAULT_PORT } from './mailServer.js';
import { NO_STATUS, SETTINGS_FAILED, SETTINGS_PAGE } from './settingsPage.js';
import { useBesideForm } from './useBesideForm.js';
import type { EmailConfig, StatusLine } from './types.js';
import { EMAIL_LENGTH } from '../../core/contactLimits.js';
import type { EmailConfigOut, TestEmailSentOut } from '../../core/apiTypes/index.js';

const PATH = '/api/integrations/email';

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

function EmailState({ cfg }: { cfg: EmailConfig }) {
  if (cfg.configured) return <Tag tone="ok">Enabled</Tag>;
  return <Tag tone="danger">{cfg.has_password && !cfg.enabled ? 'Configured (Disabled)' : 'Not Configured'}</Tag>;
}

const formOf = (cfg: EmailConfig | undefined, wanted: boolean) => ({
  smtp_host: cfg?.smtp_host || DEFAULT_HOST,
  smtp_port: String(cfg?.smtp_port || DEFAULT_PORT),
  sender_email: cfg?.sender_email || '',
  smtp_username: cfg?.smtp_username || '',
  app_password: '',
  enabled: cfg?.has_password ? Boolean(cfg.enabled) : wanted,
});

export default function EmailTab({ isManagedLocked }: { isManagedLocked: boolean }) {
  const showToast = useToast();
  const loaded = useApi<EmailConfigOut>(PATH, SETTINGS_FAILED);
  const cfg = loaded.data;
  // Without a password the server's switch is always off, so the person's own choice stays.
  const [wanted, setWanted] = useState(true);
  const [testRecipient, setTestRecipient] = useState('');
  const [message, setMessage] = useState<StatusLine>(NO_STATUS);
  const form = useAppForm({
    values: formOf(cfg, wanted),
    blankAfter: true, // the password is not left on the page
    ...SETTINGS_PAGE,
    send: ({ app_password, ...values }) => {
      setMessage(NO_STATUS);
      return api<EmailConfigOut>(PATH, {
        method: 'PUT',
        body: JSON.stringify({
          smtp_host: values.smtp_host.trim() || DEFAULT_HOST,
          smtp_port: Number(values.smtp_port) || DEFAULT_PORT,
          smtp_username: values.smtp_username.trim(),
          sender_email: values.sender_email.trim(),
          enabled: values.enabled,
          app_password: app_password.trim() || undefined,
        }),
      });
    },
    done: (updated, values) => {
      setWanted(values.enabled);
      loaded.change(() => updated);
      setMessage({ text: 'Outgoing SMTP settings saved.', isError: false });
      showToast('Email settings saved', 'ok');
    },
  });
  const [working, run] = useBesideForm(form);
  const busy = form.busy || working;

  const sendTest = () => run(async () => {
    setMessage({ text: 'Sending test email…', isError: false });
    try {
      const { config, message: text } = await api<TestEmailSentOut>(`${PATH}/test`, { method: 'POST', body: JSON.stringify({ to_email: testRecipient.trim() }) });
      if (config) loaded.change(() => config);
      setMessage({ text, isError: false });
      showToast(text, 'ok');
    } catch (err) {
      setMessage({ text: (err as Error).message, isError: true });
    }
  });

  const remove = () => run(async () => {
    const updated = await api<EmailConfigOut>(PATH, { method: 'DELETE' });
    setWanted(true);
    loaded.change(() => updated);
    form.startOver();
    setTestRecipient('');
    setMessage({ text: 'Email configuration removed.', isError: false });
    showToast('Email configuration removed', 'ok');
  });

  return (
    <>
      <SectionLoadError message={loaded.error} onRetry={loaded.reload} />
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
          {cfg && <EmailState cfg={cfg} />}
        </div>

        {!isManagedLocked && cfg?.has_password && <EmailSummary emailCfg={cfg} />}

        <Form of={form} className="single-column column-narrow" fields={{ username: 'em-user' }}>
          {!isManagedLocked && (
            <>
              <EmailServerFields form={form} cfg={cfg} />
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
              <div className="actions">
                <BusyButton type="submit" className="btn primary" busy={busy || !cfg}>{busy ? 'Saving…' : 'Save Email Settings'}</BusyButton>
                <BusyButton className="btn" busy={busy || !cfg?.has_password || !testRecipient.trim()} onClick={sendTest}>Send Test Email</BusyButton>
                {cfg?.has_password && <BusyButton className="btn danger" busy={busy} onClick={remove}>Remove Email Config</BusyButton>}
              </div>
            </>
          )}

          {message.text && (
            <div className={message.isError ? 'error-msg' : 'ok-msg'} role={message.isError ? 'alert' : 'status'}>
              {message.text}
            </div>
          )}
        </Form>
      </div>
    </>
  );
}

export type EmailForm = AppForm<ReturnType<typeof formOf>>;
