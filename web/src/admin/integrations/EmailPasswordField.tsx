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
import { useWatch } from 'react-hook-form';
import LiveStatus from '../../core/LiveStatus.jsx';
import RequiredMark from '../../core/RequiredMark.jsx';
import { DEFAULT_HOST, DEFAULT_PORT } from './mailServer.js';
import type { EmailForm } from './EmailTab.jsx';
import type { EmailConfig } from './types.js';

/** The server does not use the saved password for another host, port or name. */
const isAnotherServer = (cfg: EmailConfig | undefined, host: string, port: string, username: string) => (
  (host.trim() || DEFAULT_HOST).toLowerCase() !== (cfg?.smtp_host || DEFAULT_HOST).toLowerCase()
  || (Number(port) || DEFAULT_PORT) !== (cfg?.smtp_port || DEFAULT_PORT)
  || username.trim() !== (cfg?.smtp_username || '')
);

export default function EmailPasswordField({ form, cfg }: { form: EmailForm; cfg?: EmailConfig }) {
  const [host, port, username] = useWatch({ control: form.control, name: ['smtp_host', 'smtp_port', 'smtp_username'] });
  const smtpNeedsPassword = Boolean(cfg?.has_password) && isAnotherServer(cfg, host, port, username);
  return (
    <div className="field">
      <label htmlFor="em-pass">
        {!cfg?.has_password
          ? 'SMTP Password / App Password'
          : smtpNeedsPassword
            ? 'SMTP Password / App Password (enter it again)'
            : 'Replace SMTP Password / App Password (leave blank to keep current)'}
        {smtpNeedsPassword && <RequiredMark />}
      </label>
      <input
        id="em-pass"
        type="password"
        autoComplete="new-password"
        required={smtpNeedsPassword}
        aria-describedby={smtpNeedsPassword ? 'em-pass-note' : undefined}
        placeholder={cfg?.has_password && !smtpNeedsPassword ? 'Enter new password to replace…' : 'Enter SMTP password or App Password'}
        {...form.register('app_password')}
      />
      <LiveStatus id="em-pass-note" className="subtitle">
        {smtpNeedsPassword && 'You changed the SMTP server, port, or username. Enter the SMTP password again so the saved one is not sent to a different server.'}
      </LiveStatus>
    </div>
  );
}
