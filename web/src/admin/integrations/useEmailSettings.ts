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

import { useCallback, useState } from 'react';
import type React from 'react';
import { api } from '../../core/api.js';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { useUnsavedChanges } from '../../core/unsavedChanges.js';
import type { ShowToast } from '../../core/toast.jsx';
import type { EmailConfig, StatusLine } from './types.js';

interface EmailForm {
  smtpHost: string;
  smtpPort: string;
  smtpUsername: string;
  senderEmail: string;
  appPassword: string;
  emailEnabled: boolean;
}

function differsFromSaved(cfg: EmailConfig | null, form: EmailForm) {
  if (!cfg) return false;
  return form.smtpHost.trim() !== (cfg.smtp_host || 'smtp.gmail.com')
    || form.smtpPort.trim() !== String(cfg.smtp_port || 587)
    || form.smtpUsername.trim() !== (cfg.smtp_username || '')
    || form.senderEmail.trim() !== (cfg.sender_email || '')
    || Boolean(form.appPassword.trim())
    || (cfg.has_password && form.emailEnabled !== Boolean(cfg.enabled));
}

export function useEmailSettings(showToast: ShowToast) {
  const [emailCfg, setEmailCfg] = useState<EmailConfig | null>(null);
  const [smtpHost, setSmtpHost] = useState('smtp.gmail.com');
  const [smtpPort, setSmtpPort] = useState('587');
  const [smtpUsername, setSmtpUsername] = useState('');
  const [senderEmail, setSenderEmail] = useState('');
  const [appPassword, setAppPassword] = useState('');
  const [testRecipient, setTestRecipient] = useState('');
  const [emailEnabled, setEmailEnabled] = useState(true);
  const [emailBusy, setEmailBusy] = useState(false);
  const [emailMsg, setEmailMsg] = useState<StatusLine>({ text: '', isError: false });
  const [emailSaveError, setEmailSaveError] = useState<unknown>(null);

  const applyEmail = useCallback((em: EmailConfig) => {
    setEmailCfg(em);
    setSmtpHost(em.smtp_host || 'smtp.gmail.com');
    setSmtpPort(String(em.smtp_port || 587));
    setSmtpUsername(em.smtp_username || '');
    setSenderEmail(em.sender_email || '');
    setEmailEnabled(em.has_password ? Boolean(em.enabled) : true);
  }, []);

  // has_password is checked first, so the casts below hold.
  const smtpNeedsPassword = Boolean(emailCfg?.has_password) && (
    (smtpHost.trim() || 'smtp.gmail.com').toLowerCase() !== ((emailCfg as EmailConfig).smtp_host || 'smtp.gmail.com').toLowerCase()
    || (Number(smtpPort) || 587) !== Number((emailCfg as EmailConfig).smtp_port || 587)
    || smtpUsername.trim() !== ((emailCfg as EmailConfig).smtp_username || '')
  );

  useUnsavedChanges(
    Boolean(differsFromSaved(emailCfg, { smtpHost, smtpPort, smtpUsername, senderEmail, appPassword, emailEnabled })),
    { within: '/app/integrations' },
  );

  async function saveEmail(e: React.FormEvent) {
    e.preventDefault();
    setEmailSaveError(null);
    setEmailMsg({ text: '', isError: false });
    setEmailBusy(true);
    try {
      const payload: Record<string, string | number | boolean> = {
        smtp_host: smtpHost.trim() || 'smtp.gmail.com',
        smtp_port: Number(smtpPort) || 587,
        smtp_username: smtpUsername.trim(),
        sender_email: senderEmail.trim(),
        enabled: emailEnabled,
      };
      if (appPassword.trim()) payload.app_password = appPassword.trim();
      const updated = await api<EmailConfig>('/api/integrations/email', {
        method: 'PUT',
        body: JSON.stringify(payload),
      });
      setEmailCfg(updated);
      setAppPassword('');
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
      const res = await api<{ ok: true; config: EmailConfig; message: string }>('/api/integrations/email/test', {
        method: 'POST',
        body: JSON.stringify({ to_email: testRecipient.trim() }),
      });
      if (res.config) setEmailCfg(res.config);
      setEmailMsg({ text: res.message, isError: false });
      showToast(res.message, 'ok');
    } catch (err) {
      setEmailMsg({ text: (err as Error).message, isError: true });
    } finally {
      setEmailBusy(false);
  }
  }

  async function removeEmailConfig() {
    if (!(await confirmAction({ title: 'Remove stored SMTP password and disable email notifications?', message: 'All email from the site stops. To send again, enter the password again.', confirmLabel: 'Remove', danger: true }))) return;
    setEmailBusy(true);
    try {
      const updated = await api<EmailConfig>('/api/integrations/email', { method: 'DELETE' });
      setEmailCfg(updated);
      setSmtpHost('smtp.gmail.com');
      setSmtpPort('587');
      setSmtpUsername('');
      setSenderEmail('');
      setAppPassword('');
      setTestRecipient('');
      setEmailMsg({ text: 'Email configuration removed.', isError: false });
      showToast('Email configuration removed', 'ok');
    } catch (err) {
      setEmailMsg({ text: (err as Error).message, isError: true });
    } finally {
      setEmailBusy(false);
  }
  }

  return {
    emailCfg, smtpHost, setSmtpHost, smtpPort, setSmtpPort, smtpUsername, setSmtpUsername, senderEmail, setSenderEmail,
    appPassword, setAppPassword, testRecipient, setTestRecipient, emailEnabled, setEmailEnabled, emailBusy, emailMsg,
    emailSaveError, smtpNeedsPassword, applyEmail, saveEmail, sendTestEmail, removeEmailConfig,
  };
}

export type EmailSettings = ReturnType<typeof useEmailSettings>;
