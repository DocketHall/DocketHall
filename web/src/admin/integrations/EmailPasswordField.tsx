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
import LiveStatus from '../../core/LiveStatus.jsx';
import RequiredMark from '../../core/RequiredMark.jsx';
import type { EmailSettings } from './useEmailSettings.js';

export default function EmailPasswordField({ email }: { email: EmailSettings }) {
  const { emailCfg, smtpNeedsPassword, appPassword, setAppPassword } = email;
  return (
    <div className="field">
      <label htmlFor="em-pass">
        {!emailCfg?.has_password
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
        placeholder={emailCfg?.has_password && !smtpNeedsPassword ? 'Enter new password to replace…' : 'Enter SMTP password or App Password'}
        value={appPassword}
        onChange={(e) => setAppPassword(e.target.value)}
      />
      <LiveStatus id="em-pass-note" className="subtitle">
        {smtpNeedsPassword && 'You changed the SMTP server, port, or username. Enter the SMTP password again so the saved one is not sent to a different server.'}
      </LiveStatus>
    </div>
  );
}
