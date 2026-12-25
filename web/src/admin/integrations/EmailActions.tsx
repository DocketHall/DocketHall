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
import BusyButton from '../../core/BusyButton.jsx';
import type { EmailSettings } from './useEmailSettings.js';

export default function EmailActions({ email, isManagedLocked }: { email: EmailSettings; isManagedLocked: boolean }) {
  const { emailCfg, testRecipient, emailBusy, sendTestEmail, removeEmailConfig } = email;
  return (
      <div className="actions">
        {!isManagedLocked && (
          <BusyButton type="submit" className="btn primary" busy={emailBusy || !emailCfg}>
            {emailBusy ? 'Saving…' : 'Save Email Settings'}
          </BusyButton>
        )}
        {!isManagedLocked && (
          <BusyButton
            type="button"
            className="btn"
            busy={emailBusy || !emailCfg?.has_password || !testRecipient.trim()}
            onClick={sendTestEmail}
          >
            Send Test Email
          </BusyButton>
        )}
        {!isManagedLocked && emailCfg?.has_password && (
          <BusyButton
            type="button"
            className="btn danger"
            busy={emailBusy}
            onClick={removeEmailConfig}
          >
            Remove Email Config
          </BusyButton>
        )}
      </div>
  );
}
