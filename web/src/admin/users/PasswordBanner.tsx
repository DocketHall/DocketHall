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
import { useToast } from '../../core/toast.jsx';
import type { TemporaryPassword } from './types.js';

interface PasswordBannerProps {
  pwBanner: TemporaryPassword;
  copied: boolean;
  setCopied: (copied: boolean) => void;
  onDismiss: () => void;
}

/** A temporary password, shown once. */
export default function PasswordBanner({ pwBanner, copied, setCopied, onDismiss }: PasswordBannerProps) {
  const showToast = useToast();
  return (
    <div className="banner show" role="status">
      <div>
        <strong>Temporary password for {pwBanner.username}:</strong>{' '}
        <code>{pwBanner.password}</code>{' '}
        <span className="muted">(shown once)</span>
        {pwBanner.invitedAt && (
          <div>An invitation was emailed to {pwBanner.invitedAt}. It lets them choose their own password for 3 days, so they do not need this one.</div>
        )}
        {pwBanner.invitedAt === '' && <div>No email was sent. Give them the username and this password yourself, in a safe way.</div>}
      </div>
      <div className="actions">
        <button
          type="button"
          className="btn sm"
          onClick={async () => {
            try {
              await navigator.clipboard.writeText(pwBanner.password);
              setCopied(true);
            } catch {
              // The clipboard is missing or blocked in non-HTTPS or restricted contexts.
              showToast('The password could not be copied. Select it and copy it yourself.', 'error');
            }
          }}
        >
          {copied ? 'Copied' : 'Copy'}
        </button>
        <button type="button" className="btn sm" onClick={onDismiss}>
          Dismiss
        </button>
      </div>
    </div>
  );
}
