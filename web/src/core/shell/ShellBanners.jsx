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
import BusyButton from '../BusyButton.jsx';
import { downloadBackupArchive } from '../api.js';

export function SessionBanners({ headerHeight, sessionWarnMinutes, sessionExpired, extendingSession, handleExtendSession }) {
  return (
    <div className="session-banners u-position-sticky u-z-index-40" style={{ top: headerHeight }}>
    {sessionWarnMinutes !== null && (
      <div
        className="banner show u-background-amber-50 u-border-color-amber-500 u-color-amber-900 u-margin-bottom-1rem"
        role="alert"
      >
        <span>
          <strong>Session Expiring Soon:</strong> Your session will expire in about {sessionWarnMinutes} minute{sessionWarnMinutes === 1 ? '' : 's'}. Extend your session to avoid losing unsaved work.
        </span>
        <BusyButton
          type="button"
          className="btn sm primary"
          busy={extendingSession}
          onClick={handleExtendSession}
        >
          {extendingSession ? 'Extending…' : 'Stay Signed In'}
        </BusyButton>
      </div>
    )}

    {sessionExpired && (
      <div className="banner show u-background-amber-50 u-border-color-amber-500 u-color-amber-900 u-margin-bottom-1rem" role="alert">
        <span><strong>Your session has ended.</strong> Copy any unsaved text, then sign in again.</span>
        <a className="btn sm primary" href={`/?next=${encodeURIComponent(`${location.pathname}${location.search}`)}`}>Sign in</a>
      </div>
    )}
    </div>
  );
}

/** Warnings about this account and this installation. */
export function AccountBanners({ me, backupStatus, openPasswordDialog, refreshBackupBanner, showToast }) {
  return (
    <>
      {me?.is_default_password && (
        <div
          className="banner show u-background-red-50 u-border-color-red-400 u-color-red-800 u-margin-bottom-1rem"
          role="alert"
        >
          <span>
            <strong>Security Warning:</strong> You are signed in with the default administrator password (<code>admin</code>). Please change your password immediately.
          </span>
          <button
            type="button"
            className="btn sm danger"
            onClick={openPasswordDialog}
          >
            Change Password Now
          </button>
        </div>
      )}

      {backupStatus.overdue && me?.can_manage_infra && (
        <div className="banner show u-background-red-50 u-border-color-red-300 u-color-red-800 u-margin-bottom-1rem" role="alert">
          <span>
            {backupStatus.last_backup_at
              ? `Backup reminder: Last backup was ${backupStatus.days_since_backup} day(s) ago (interval: every ${backupStatus.reminder_days} days).`
              : `Backup reminder: No backup has been downloaded yet (interval: every ${backupStatus.reminder_days} days).`}
          </span>
          <button
            type="button"
            className="btn sm primary"
            onClick={() => downloadBackupArchive(refreshBackupBanner, showToast).catch(e => showToast(e.message, 'error'))}
          >
            Download Backup Now
          </button>
        </div>
      )}

    </>
  );
}
