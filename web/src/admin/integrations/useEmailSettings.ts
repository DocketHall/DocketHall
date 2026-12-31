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

import { useState } from 'react';
import type React from 'react';
import { api } from '../../core/api.js';
import { useRecordEdits } from '../../core/recordForm.js';
import type { ShowToast } from '../../core/toast.jsx';
import { useApi } from '../../core/useApi.js';
import { SETTINGS_PAGE, SETTINGS_FAILED } from './settingsPage.js';
import type { EmailConfig, StatusLine } from './types.js';
import type { EmailConfigOut, TestEmailSentOut } from '../../core/apiTypes/index.js';

const formOf = (cfg?: EmailConfig) => ({
  smtpHost: cfg?.smtp_host || 'smtp.gmail.com',
  smtpPort: String(cfg?.smtp_port || 587),
  smtpUsername: cfg?.smtp_username || '',
  senderEmail: cfg?.sender_email || '',
  appPassword: '',
  emailEnabled: cfg?.has_password ? Boolean(cfg.enabled) : true,
});

export function useEmailSettings(showToast: ShowToast) {
  const loaded = useApi<EmailConfigOut>('/api/integrations/email', SETTINGS_FAILED);
  const emailCfg = loaded.data;
  const saved = formOf(emailCfg);
  const edits = useRecordEdits('email', saved, SETTINGS_PAGE);
  const form = edits.values;
  const [testRecipient, setTestRecipient] = useState('');
  const [emailBusy, setEmailBusy] = useState(false);
  const [emailMsg, setEmailMsg] = useState<StatusLine>({ text: '', isError: false });
  const [emailSaveError, setEmailSaveError] = useState<unknown>(null);

  const smtpNeedsPassword = Boolean(emailCfg?.has_password) && (
    (form.smtpHost.trim() || 'smtp.gmail.com').toLowerCase() !== saved.smtpHost.toLowerCase()
    || (Number(form.smtpPort) || 587) !== Number(saved.smtpPort)
    || form.smtpUsername.trim() !== saved.smtpUsername
  );

  async function saveEmail(e: React.FormEvent) {
    e.preventDefault();
    setEmailSaveError(null);
    setEmailMsg({ text: '', isError: false });
    setEmailBusy(true);
    try {
      const payload: Record<string, string | number | boolean> = {
        smtp_host: form.smtpHost.trim() || 'smtp.gmail.com',
        smtp_port: Number(form.smtpPort) || 587,
        smtp_username: form.smtpUsername.trim(),
        sender_email: form.senderEmail.trim(),
        enabled: form.emailEnabled,
      };
      if (form.appPassword.trim()) payload.app_password = form.appPassword.trim();
      const updated = await api<EmailConfigOut>('/api/integrations/email', {
        method: 'PUT',
        body: JSON.stringify(payload),
      });
      loaded.change(() => updated);
      // Without a password the server's switch is always off, so the person's own choice stays.
      const { emailEnabled: _choice, ...others } = form;
      edits.markSaved(updated.has_password ? form : others);
      setEmailMsg({ text: 'Outgoing SMTP settings saved.', isError: false });
      showToast('Email settings saved', 'ok');
    } catch (err) {
      setEmailSaveError(err);
    } finally {
      setEmailBusy(false);
    }
  }

  async function sendTestEmail() {
    setEmailMsg({ text: 'Sending test email…', isError: false });
    setEmailBusy(true);
    try {
      const res = await api<TestEmailSentOut>('/api/integrations/email/test', {
        method: 'POST',
        body: JSON.stringify({ to_email: testRecipient.trim() }),
      });
      const { config } = res;
      if (config) loaded.change(() => config);
      setEmailMsg({ text: res.message, isError: false });
      showToast(res.message, 'ok');
    } catch (err) {
      setEmailMsg({ text: (err as Error).message, isError: true });
    } finally {
      setEmailBusy(false);
    }
  }

  async function removeEmailConfig() {
    setEmailSaveError(null);
    setEmailBusy(true);
    try {
      const updated = await api<EmailConfigOut>('/api/integrations/email', { method: 'DELETE' });
      loaded.change(() => updated);
      edits.markSaved(form);
      setTestRecipient('');
      setEmailMsg({ text: 'Email configuration removed.', isError: false });
      showToast('Email configuration removed', 'ok');
    } catch (err) {
      setEmailSaveError(err);
    } finally {
      setEmailBusy(false);
    }
  }

  return {
    emailCfg, form, type: edits.setValues, testRecipient, setTestRecipient, emailBusy, emailMsg, emailSaveError, smtpNeedsPassword,
    loadError: loaded.error, reload: loaded.reload, saveEmail, sendTestEmail, removeEmailConfig,
  };
}

export type EmailSettings = ReturnType<typeof useEmailSettings>;
